"""Use cases behind the routes: create, stop and clean up sessions.

Routes stay thin (parse, call, respond); every decision lives here.
"""

import asyncio
import contextlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

from tracker.config import DetectorConfig, PipelineConfig
from tracker.core.interfaces import VideoSource
from tracker.core.sources import BrowserWebSocketSource, FileSource, PacedSource, StreamSource
from tracker.logging_setup import get_logger
from tracker.web.errors import ApiError
from tracker.web.schemas import (
    BrowserSourceIn,
    DemoSourceIn,
    SessionCreate,
    StreamSourceIn,
    UploadSourceIn,
)
from tracker.web.session_manager import BuilderFactory, Session, SessionManager
from tracker.web.settings import WebSettings
from tracker.web.uploads import UploadStore
from tracker.web.url_guard import check_stream_url

logger = get_logger(__name__)


class SessionService:
    """Creates sessions from API requests and keeps resources tidy."""

    def __init__(
        self,
        *,
        manager: SessionManager,
        uploads: UploadStore,
        settings: WebSettings,
        base_config: PipelineConfig,
        builder_factory: BuilderFactory,
    ) -> None:
        self._manager = manager
        self._uploads = uploads
        self._settings = settings
        self._base = base_config
        self._builder_factory = builder_factory
        self._stopping: set[asyncio.Task[None]] = set()  # strong refs until done

    @property
    def manager(self) -> SessionManager:
        """The session registry."""
        return self._manager

    def _config_for(self, request: SessionCreate) -> PipelineConfig:
        updates: dict[str, Any] = {}
        if request.classes is not None:
            updates["classes"] = request.classes
        if request.confidence is not None:
            updates["confidence"] = request.confidence
        detector = DetectorConfig.model_validate({**self._base.detector.model_dump(), **updates})
        tracker = self._base.tracker
        if request.tracker is not None:
            tracker = tracker.model_copy(update={"name": request.tracker})
        return self._base.model_copy(update={"detector": detector, "tracker": tracker})

    def _file_factory(self, path: Path) -> Callable[[], VideoSource]:
        source_cfg = self._base.source

        def factory() -> VideoSource:
            # Real-time pacing: a dashboard should play at the video's own speed.
            return PacedSource(
                FileSource(
                    path, resize_width=source_cfg.resize_width, frame_skip=source_cfg.frame_skip
                )
            )

        return factory

    async def create(self, request: SessionCreate, owner: str) -> Session:
        """Validate the source, then start a session for ``owner``."""
        config = self._config_for(request)
        source_cfg = self._base.source
        browser: BrowserWebSocketSource | None = None
        on_closed: Callable[[], None] | None = None

        match request.source:
            case DemoSourceIn():
                demo = source_cfg.path
                if demo is None or not demo.is_file():
                    raise ApiError(
                        422,
                        "demo_unavailable",
                        "The demo video isn't available on this server. Upload a video instead.",
                    )
                factory = self._file_factory(demo)
            case UploadSourceIn(upload_id=upload_id):
                path = await self._uploads.claim(upload_id, owner)
                factory = self._file_factory(path)

                def on_closed() -> None:
                    self._uploads.release(path)

            case StreamSourceIn(url=url):
                await check_stream_url(url, allow_private=self._settings.allow_private_stream_hosts)

                def factory() -> VideoSource:
                    return StreamSource(
                        url,
                        resize_width=source_cfg.resize_width,
                        frame_skip=source_cfg.frame_skip,
                    )

            case BrowserSourceIn():
                browser = BrowserWebSocketSource(
                    resize_width=source_cfg.resize_width,
                    max_frame_bytes=self._settings.browser_frame_max_bytes,
                )
                browser_source = browser

                def factory() -> VideoSource:
                    return browser_source

        session = Session(
            owner=owner,
            source_kind=request.source.kind,
            config=config,
            source_factory=factory,
            builder_factory=self._builder_factory,
            browser_source=browser,
            on_closed=on_closed,
            jpeg_quality=self._settings.jpeg_quality,
            max_events=self._settings.max_events_per_session,
        )
        try:
            return self._manager.add(session)
        except ApiError:
            if on_closed is not None:
                on_closed()  # limits refused the session: free the claimed upload
            raise

    def detach(self, session_id: str) -> Session:
        """Unregister a session and stop its input, synchronously.

        No ``await`` here on purpose: callers run this first in clean-up code
        that may be cancelled (client disconnects), so the session is gone and
        the camera released even if the rest of the clean-up is interrupted.
        """
        session = self._manager.remove(session_id)
        if session is None:
            raise ApiError(404, "session_not_found", "This session has ended or doesn't exist.")
        if session.browser_source is not None:
            session.browser_source.close()  # ends the pipeline loop
        return session

    def finish_stop_in_background(self, session: Session) -> asyncio.Task[None]:
        """Start joining the session's thread and releasing its files; return the task.

        Synchronous so it can be called from clean-up code that must not await.
        Shutdown waits for these tasks.
        """
        task = asyncio.create_task(asyncio.to_thread(session.stop))
        self._stopping.add(task)
        task.add_done_callback(self._stopping.discard)
        return task

    async def finish_stop(self, session: Session) -> None:
        """Join the session's thread and release files, even if the caller is cancelled."""
        await asyncio.shield(self.finish_stop_in_background(session))

    async def stop(self, session_id: str) -> None:
        """Stop a session and release its camera, threads and files."""
        await self.finish_stop(self.detach(session_id))

    async def reap(self) -> None:
        """Stop idle or overdue sessions and delete expired uploads."""
        for session_id in self._manager.expired():
            logger.info("session_expired", session_id=session_id)
            with contextlib.suppress(ApiError):  # already gone
                await self.stop(session_id)
        await asyncio.to_thread(self._uploads.sweep)

    async def shutdown(self) -> None:
        """Stop everything (application shutdown)."""
        sessions = [s for sid in self._manager.all_ids() if (s := self._manager.remove(sid))]
        await asyncio.gather(
            *(asyncio.to_thread(s.stop) for s in sessions),
            *list(self._stopping),  # clean-ups started by disconnected clients
            return_exceptions=True,
        )

"""Processing sessions: one pipeline per viewer, running in its own thread.

Producer-Consumer: the pipeline thread produces annotated frames (into the
MJPEG sink), stats (a snapshot updated per frame) and events (on the bus).
HTTP and WebSocket handlers only consume them, so slow clients never slow
the video down, and the event loop never runs inference.

Sessions are kept in this process: a deployment with several API instances
needs sticky routing per session (see ADR 0006).
"""

import threading
import time
import uuid
from collections import deque
from collections.abc import Callable
from datetime import UTC, datetime

from tracker.config import PipelineConfig
from tracker.core.domain import Event
from tracker.core.errors import TrackerError
from tracker.core.events import EventBus
from tracker.core.interfaces import VideoSource
from tracker.core.pipeline import FrameResult, Pipeline, PipelineBuilder
from tracker.core.sinks import MjpegStreamSink
from tracker.core.sources import BrowserWebSocketSource
from tracker.logging_setup import get_logger
from tracker.web.errors import ApiError
from tracker.web.schemas import (
    LiveStats,
    SessionStatus,
    SourceKind,
    counts_from_stats,
    zones_from_stats,
)
from tracker.web.settings import WebSettings

logger = get_logger(__name__)

type BuilderFactory = Callable[[PipelineConfig], PipelineBuilder]

GENERIC_FAILURE = "Something went wrong while processing the video. Please try again."
_ACTIVE: frozenset[SessionStatus] = frozenset({"starting", "running"})


class Session:
    """One running (or finished) pipeline and everything viewers can read from it."""

    def __init__(  # noqa: PLR0913 - wiring for one session
        self,
        *,
        owner: str,
        source_kind: SourceKind,
        config: PipelineConfig,
        source_factory: Callable[[], VideoSource],
        builder_factory: BuilderFactory,
        browser_source: BrowserWebSocketSource | None = None,
        on_closed: Callable[[], None] | None = None,
        jpeg_quality: int = 80,
        max_events: int = 10_000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.id = uuid.uuid4().hex
        self.owner = owner
        self.source_kind = source_kind
        self.created_at = datetime.now(UTC)
        self.browser_source = browser_source
        self.bus = EventBus()
        self.mjpeg = MjpegStreamSink(quality=jpeg_quality)
        self._config = config
        self._source_factory = source_factory
        self._builder_factory = builder_factory
        self._on_closed = on_closed
        self._clock = clock
        self._events: deque[Event] = deque(maxlen=max_events)
        self._lock = threading.Lock()
        self._status: SessionStatus = "starting"
        self._message: str | None = None
        self._stats = LiveStats(status="starting")
        self._frames = 0
        self._pipeline: Pipeline | None = None
        self._stop_requested = threading.Event()
        self._closed = False
        self._thread = threading.Thread(
            target=self._run, name=f"session-{self.id[:8]}", daemon=True
        )
        self.started_at = clock()
        self.last_active = self.started_at
        self.bus.subscribe(self._record_event)

    # ------------------------------------------------------------ lifecycle

    def start(self) -> None:
        """Start processing in a background thread."""
        self._thread.start()
        logger.info("session_started", session_id=self.id, source_kind=self.source_kind)

    def _run(self) -> None:
        try:
            source = self._source_factory()
            pipeline = (
                self._builder_factory(self._config)
                .with_source(source)
                .with_event_bus(self.bus)
                .add_sink(self.mjpeg)
                .add_result_listener(self._on_result)
                .build()
            )
            with self._lock:
                self._pipeline = pipeline
            if self._stop_requested.is_set():
                pipeline.stop()
            self._set_status("running")
            pipeline.run()
            self._set_status("stopped" if self._stop_requested.is_set() else "finished")
        except TrackerError as exc:
            self._set_status("failed", str(exc))
        except Exception:
            logger.exception("session_failed", session_id=self.id)
            self._set_status("failed", GENERIC_FAILURE)
        finally:
            self.mjpeg.close()

    def stop(self, timeout: float = 5.0) -> None:
        """Stop processing and release every resource. Blocking; idempotent."""
        self._stop_requested.set()
        if self.browser_source is not None:
            self.browser_source.close()
        with self._lock:
            pipeline = self._pipeline
        if pipeline is not None:
            pipeline.stop()
        if self._thread.is_alive():
            self._thread.join(timeout)
            if self._thread.is_alive():
                logger.warning("session_thread_still_running", session_id=self.id)
        self.mjpeg.close()
        with self._lock:
            if self._closed:
                return
            self._closed = True
            if self._status in _ACTIVE:
                self._status = "stopped"
        if self._on_closed is not None:
            self._on_closed()
        logger.info("session_stopped", session_id=self.id)

    # -------------------------------------------------------------- updates

    def _on_result(self, result: FrameResult) -> None:
        with self._lock:
            self._frames += 1
            self._stats = LiveStats(
                status=self._status,
                fps=round(result.fps, 1),
                frames=self._frames,
                active_tracks=len(result.tracks),
                unique_tracks=result.unique_tracks,
                position_s=round(result.timestamp, 2),
                counts=counts_from_stats(result.stats),
                zones=zones_from_stats(result.stats),
            )

    def _record_event(self, event: Event) -> None:
        with self._lock:
            self._events.append(event)

    def _set_status(self, status: SessionStatus, message: str | None = None) -> None:
        with self._lock:
            if self._closed and status in _ACTIVE:
                return
            self._status = status
            self._message = message
        logger.info("session_status", session_id=self.id, status=status)

    # ---------------------------------------------------------------- reads

    @property
    def status(self) -> SessionStatus:
        """Current lifecycle state."""
        with self._lock:
            return self._status

    @property
    def message(self) -> str | None:
        """A human explanation when the session failed."""
        with self._lock:
            return self._message

    @property
    def is_active(self) -> bool:
        """Starting or running (counts towards the session limits)."""
        return self.status in _ACTIVE

    def snapshot(self) -> LiveStats:
        """Latest stats with the current status."""
        with self._lock:
            return self._stats.model_copy(update={"status": self._status, "message": self._message})

    def events(self) -> list[Event]:
        """Every recorded event, oldest first."""
        with self._lock:
            return list(self._events)

    def touch(self) -> None:
        """Mark the session as being watched (postpones idle cleanup)."""
        self.last_active = self._clock()

    def idle_for(self) -> float:
        """Seconds since a viewer last interacted with the session."""
        return self._clock() - self.last_active

    def age(self) -> float:
        """Seconds since the session was created."""
        return self._clock() - self.started_at


class SessionManager:
    """Owns every session in this process and enforces the limits."""

    def __init__(self, settings: WebSettings) -> None:
        self._settings = settings
        self._sessions: dict[str, Session] = {}
        self._lock = threading.Lock()

    def add(self, session: Session) -> Session:
        """Register and start ``session`` if limits allow it."""
        with self._lock:
            active = [s for s in self._sessions.values() if s.is_active]
            if sum(1 for s in active if s.owner == session.owner) >= (
                self._settings.max_sessions_per_client
            ):
                raise ApiError(
                    429,
                    "too_many_sessions",
                    "You already have the maximum number of live sessions. Stop one first.",
                )
            if len(active) >= self._settings.max_sessions:
                raise ApiError(
                    503,
                    "server_busy",
                    "The server is busy right now. Please try again in a few minutes.",
                    headers={"Retry-After": "60"},
                )
            self._sessions[session.id] = session
        session.start()
        return session

    def get(self, session_id: str) -> Session:
        """Look up a session or raise a 404."""
        with self._lock:
            session = self._sessions.get(session_id)
        if session is None:
            raise ApiError(404, "session_not_found", "This session has ended or doesn't exist.")
        return session

    def remove(self, session_id: str) -> Session | None:
        """Forget a session (the caller stops it)."""
        with self._lock:
            return self._sessions.pop(session_id, None)

    def expired(self) -> list[str]:
        """Sessions idle for too long or past their maximum duration."""
        settings = self._settings
        with self._lock:
            sessions = list(self._sessions.values())
        return [
            s.id
            for s in sessions
            if s.idle_for() > settings.session_idle_timeout_s
            or s.age() > settings.session_max_duration_s
        ]

    def all_ids(self) -> list[str]:
        """Every known session id."""
        with self._lock:
            return list(self._sessions)

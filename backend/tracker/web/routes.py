"""HTTP routes (``/api/v1``). Thin: validate, delegate to the service, respond."""

import asyncio
import csv
import io
from collections.abc import AsyncIterator
from typing import Annotated, cast

from fastapi import APIRouter, Depends, Path, Request, Response, status
from fastapi.responses import StreamingResponse

from tracker import __version__
from tracker.core.sinks.csv_logger import CSV_COLUMNS, event_to_row
from tracker.web.errors import ApiError
from tracker.web.rate_limit import RateLimiter, client_key
from tracker.web.schemas import (
    HEX_ID,
    HealthInfo,
    ReadyInfo,
    SessionCreate,
    SessionInfo,
    SessionLinks,
    UploadInfo,
)
from tracker.web.service import SessionService
from tracker.web.session_manager import Session
from tracker.web.settings import WebSettings
from tracker.web.state import Readiness
from tracker.web.uploads import UploadStore

API_PREFIX = "/api/v1"
_STREAM_BOUNDARY = "frame"
_STREAM_POLL_SECONDS = 0.5

SessionId = Annotated[str, Path(pattern=HEX_ID)]


def get_service(request: Request) -> SessionService:
    """Return the session service stored on the app at startup."""
    return cast("SessionService", request.app.state.service)


def get_uploads(request: Request) -> UploadStore:
    """Return the upload store stored on the app at startup."""
    return cast("UploadStore", request.app.state.uploads)


def get_readiness(request: Request) -> Readiness:
    """Return the model loading state."""
    return cast("Readiness", request.app.state.readiness)


Service = Annotated[SessionService, Depends(get_service)]
Uploads = Annotated[UploadStore, Depends(get_uploads)]
ReadinessDep = Annotated[Readiness, Depends(get_readiness)]


def session_info(session: Session) -> SessionInfo:
    """Public view of a session."""
    base = f"{API_PREFIX}/sessions/{session.id}"
    return SessionInfo(
        session_id=session.id,
        status=session.status,
        source_kind=session.source_kind,
        created_at=session.created_at,
        message=session.message,
        links=SessionLinks(
            stream=f"{base}/stream", websocket=f"{base}/ws", events_csv=f"{base}/events.csv"
        ),
    )


async def _mjpeg(session: Session) -> AsyncIterator[bytes]:
    """multipart/x-mixed-replace body: one JPEG part per new frame."""
    subscription = session.mjpeg.subscribe()
    try:
        while True:
            jpeg = await asyncio.to_thread(subscription.get, _STREAM_POLL_SECONDS)
            if jpeg is None:
                if session.mjpeg.closed:
                    break
                continue
            session.touch()
            yield (
                f"--{_STREAM_BOUNDARY}\r\nContent-Type: image/jpeg\r\n"
                f"Content-Length: {len(jpeg)}\r\n\r\n"
            ).encode() + jpeg + b"\r\n"
    finally:
        subscription.close()


def _events_csv(session: Session) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CSV_COLUMNS)
    writer.writeheader()
    writer.writerows(event_to_row(event) for event in session.events())
    return buffer.getvalue()


def build_router(settings: WebSettings, limiter: RateLimiter) -> APIRouter:
    """Create the versioned API router with the configured rate limits."""
    router = APIRouter(prefix=API_PREFIX)
    default_limit = Depends(limiter.limit(settings.rate_limit_default, "default"))
    session_limit = Depends(limiter.limit(settings.rate_limit_sessions, "sessions"))
    upload_limit = Depends(limiter.limit(settings.rate_limit_uploads, "uploads"))

    @router.get("/health", tags=["health"])
    async def health(readiness: ReadinessDep) -> HealthInfo:
        """Liveness: the process is up. Also reports whether the model is loaded."""
        return HealthInfo(
            model_loaded=readiness.model_loaded, device=readiness.device, version=__version__
        )

    @router.get("/ready", tags=["health"], responses={503: {"description": "Model loading"}})
    async def ready(readiness: ReadinessDep) -> ReadyInfo:
        """Readiness: 200 once the detection model is loaded, 503 before."""
        if not readiness.model_loaded:
            raise ApiError(503, "not_ready", "The detection model is still loading.")
        return ReadyInfo()

    @router.post(
        "/uploads",
        status_code=status.HTTP_201_CREATED,
        tags=["uploads"],
        dependencies=[upload_limit],
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {
                    media: {"schema": {"type": "string", "format": "binary"}}
                    for media in ("video/mp4", "video/quicktime", "video/webm", "video/x-msvideo")
                },
            }
        },
    )
    async def upload_video(request: Request, uploads: Uploads) -> UploadInfo:
        """Upload a video: send the file as the raw body with its video Content-Type."""
        return await uploads.save(
            request.stream(),
            content_type=request.headers.get("content-type"),
            content_length=request.headers.get("content-length"),
            owner=client_key(request),
        )

    @router.post(
        "/sessions",
        status_code=status.HTTP_201_CREATED,
        tags=["sessions"],
        dependencies=[session_limit],
    )
    async def create_session(
        body: SessionCreate, request: Request, service: Service, readiness: ReadinessDep
    ) -> SessionInfo:
        """Start detecting and tracking on a source."""
        if not readiness.model_loaded:
            raise ApiError(
                503,
                "not_ready",
                "The detection model is still loading. Try again in a moment.",
                headers={"Retry-After": "10"},
            )
        session = await service.create(body, owner=client_key(request))
        return session_info(session)

    @router.get("/sessions/{session_id}", tags=["sessions"], dependencies=[default_limit])
    async def get_session(session_id: SessionId, service: Service) -> SessionInfo:
        """Return the current state of a session."""
        session = service.manager.get(session_id)
        session.touch()
        return session_info(session)

    @router.get(
        "/sessions/{session_id}/stream",
        tags=["sessions"],
        response_class=StreamingResponse,
        responses={200: {"content": {"multipart/x-mixed-replace": {}}}},
    )
    async def stream(session_id: SessionId, service: Service) -> StreamingResponse:
        """Annotated video as MJPEG (use it as an ``<img>`` source)."""
        session = service.manager.get(session_id)
        return StreamingResponse(
            _mjpeg(session),
            media_type=f"multipart/x-mixed-replace; boundary={_STREAM_BOUNDARY}",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    @router.get(
        "/sessions/{session_id}/events.csv",
        tags=["sessions"],
        dependencies=[default_limit],
        response_class=Response,
        responses={200: {"content": {"text/csv": {}}}},
    )
    async def events_csv(session_id: SessionId, service: Service) -> Response:
        """Every event of the session as a CSV download."""
        session = service.manager.get(session_id)
        filename = f"session-{session_id[:8]}-events.csv"
        return Response(
            _events_csv(session),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Cache-Control": "no-store",
            },
        )

    @router.delete(
        "/sessions/{session_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        tags=["sessions"],
        dependencies=[default_limit],
    )
    async def delete_session(session_id: SessionId, service: Service) -> Response:
        """Stop a session and release its resources."""
        await service.stop(session_id)
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    return router

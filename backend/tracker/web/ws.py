"""WebSocket ``/api/v1/sessions/{id}/ws``.

Server -> client (JSON text): ``LiveStats`` every ``stats_interval_s`` and a
``LiveEvent`` as soon as an analyzer publishes one.
Client -> server (binary): JPEG frames, only for ``browser`` sessions.

Events cross from the pipeline thread to the event loop through
``call_soon_threadsafe`` into a bounded queue; if a client is too slow the
oldest events are dropped rather than growing memory.
"""

import asyncio
import contextlib
import re
from typing import cast

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from tracker.core.domain import Event
from tracker.logging_setup import get_logger
from tracker.web.errors import ApiError
from tracker.web.schemas import HEX_ID, live_event
from tracker.web.service import SessionService
from tracker.web.session_manager import Session
from tracker.web.settings import WebSettings

logger = get_logger(__name__)

POLICY_VIOLATION = 1008
_EVENT_QUEUE_SIZE = 256
_HEX_ID = re.compile(HEX_ID)


def _offer(queue: asyncio.Queue[Event], event: Event) -> None:
    if queue.full():
        queue.get_nowait()
    queue.put_nowait(event)


def _log_task_failure(task: asyncio.Task[None]) -> None:
    """Done-callback: retrieve a child task's outcome so nothing is left unobserved."""
    if task.cancelled():
        return
    error = task.exception()
    if error is not None and not isinstance(error, WebSocketDisconnect | RuntimeError):
        logger.warning("websocket_task_failed", error=type(error).__name__)


def _origin_allowed(websocket: WebSocket, settings: WebSettings) -> bool:
    """Block cross-site WebSocket hijacking: browsers always send ``Origin``."""
    origin = websocket.headers.get("origin")
    return origin is None or origin.rstrip("/") in settings.cors_origins


async def _send_loop(
    websocket: WebSocket, session: Session, events: asyncio.Queue[Event], interval: float
) -> None:
    loop = asyncio.get_running_loop()
    next_stats = loop.time()
    while True:
        timeout = max(0.0, next_stats - loop.time())
        try:
            event = await asyncio.wait_for(events.get(), timeout)
        except TimeoutError:
            await websocket.send_text(session.snapshot().model_dump_json())
            session.touch()
            next_stats = loop.time() + interval
            continue
        await websocket.send_text(live_event(event).model_dump_json(exclude_none=True))


async def _receive_loop(websocket: WebSocket, session: Session) -> None:
    while True:
        message = await websocket.receive()
        if message["type"] == "websocket.disconnect":
            return
        data = message.get("bytes")
        if data and session.browser_source is not None:
            await asyncio.to_thread(session.browser_source.push_jpeg, data)
            session.touch()
        # Text messages (e.g. keep-alive pings) are ignored.


def build_ws_router(api_prefix: str) -> APIRouter:
    """Create the WebSocket router."""
    router = APIRouter(prefix=api_prefix)

    @router.websocket("/sessions/{session_id}/ws")
    async def session_ws(websocket: WebSocket, session_id: str) -> None:
        settings = cast("WebSettings", websocket.app.state.web_settings)
        service = cast("SessionService", websocket.app.state.service)
        if not _origin_allowed(websocket, settings) or not _HEX_ID.match(session_id):
            await websocket.close(code=POLICY_VIOLATION)
            return
        try:
            session = service.manager.get(session_id)
        except ApiError:
            await websocket.close(code=POLICY_VIOLATION, reason="session_not_found")
            return

        await websocket.accept()
        loop = asyncio.get_running_loop()
        events: asyncio.Queue[Event] = asyncio.Queue(maxsize=_EVENT_QUEUE_SIZE)

        def on_event(event: Event) -> None:  # runs on the pipeline thread
            with contextlib.suppress(RuntimeError):  # loop already closed at shutdown
                loop.call_soon_threadsafe(_offer, events, event)

        unsubscribe = session.bus.subscribe(on_event)
        tasks = {
            asyncio.create_task(_send_loop(websocket, session, events, settings.stats_interval_s)),
            asyncio.create_task(_receive_loop(websocket, session)),
        }
        for task in tasks:
            task.add_done_callback(_log_task_failure)
        cancelled = False
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        except asyncio.CancelledError:
            cancelled = True  # the server is tearing the connection down
            raise
        finally:
            # Clean-up is synchronous on purpose. If this handler is being
            # cancelled, awaiting anything here would fight the cancellation
            # (and could be interrupted half-way), so nothing below awaits
            # unless the connection is closing normally.
            unsubscribe()
            for task in tasks:
                task.cancel()  # outcomes are collected by _log_task_failure
            detached: Session | None = None
            if session.source_kind == "browser":
                # The camera lives in this browser tab: when it leaves, stop the session.
                with contextlib.suppress(ApiError):  # already stopped (e.g. DELETE)
                    detached = service.detach(session.id)
            if detached is not None:
                # Joining the pipeline thread continues in the background.
                service.finish_stop_in_background(detached)
            if not cancelled:
                with contextlib.suppress(RuntimeError):
                    await websocket.close()

    return router

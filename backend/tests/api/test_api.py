import asyncio
import contextlib
import threading
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from tests.api.conftest import (
    ALLOWED_ORIGIN,
    ClientFactory,
    jpeg_frame,
    wait_for_status,
    wait_until,
)
from tracker.core.errors import DetectorError

API = "/api/v1"


def create(client: TestClient, source: dict[str, Any], **extra: Any) -> dict[str, Any]:
    response = client.post(f"{API}/sessions", json={"source": source, **extra})
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


# ---------------------------------------------------------------- platform


def test_health_reports_model_and_device(make_client: ClientFactory) -> None:
    response = make_client().get(f"{API}/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "model_loaded": True,
        "device": "cpu",
        "version": "0.1.0",
    }


def test_security_headers_and_request_id(make_client: ClientFactory) -> None:
    client = make_client()

    response = client.get(f"{API}/health", headers={"X-Request-ID": "abcdef12-3456"})
    generated = client.get(f"{API}/health", headers={"X-Request-ID": "bad id!"})

    assert response.headers["x-request-id"] == "abcdef12-3456"
    assert len(generated.headers["x-request-id"]) == 32
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert "default-src 'none'" in response.headers["content-security-policy"]


def test_not_ready_until_the_model_is_loaded(make_client: ClientFactory) -> None:
    release = threading.Event()

    def slow_warmup() -> str:
        release.wait(5)
        return "cpu"

    client = make_client(warmup=slow_warmup)
    try:
        ready = client.get(f"{API}/ready")
        session = client.post(f"{API}/sessions", json={"source": {"kind": "demo"}})
    finally:
        release.set()

    assert ready.status_code == 503
    assert ready.json()["error"]["code"] == "not_ready"
    assert session.status_code == 503
    assert session.headers["retry-after"] == "10"


def test_errors_share_one_shape(make_client: ClientFactory) -> None:
    client = make_client()

    missing = client.get(f"{API}/nope")
    unknown = client.get(f"{API}/sessions/{'0' * 32}")
    bad_id = client.get(f"{API}/sessions/not-an-id")

    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"
    assert missing.json()["error"]["request_id"] == missing.headers["x-request-id"]
    assert unknown.json()["error"]["code"] == "session_not_found"
    assert bad_id.status_code == 422


def test_validation_errors_list_fields_without_echoing_input(make_client: ClientFactory) -> None:
    response = make_client().post(
        f"{API}/sessions",
        json={"source": {"kind": "demo"}, "confidence": 7, "classes": ["<script>"]},
    )

    error = response.json()["error"]
    assert response.status_code == 422
    assert error["code"] == "invalid_request"
    assert {d["field"] for d in error["details"]} == {"confidence", "classes"}
    assert "<script>" not in response.text


def test_unexpected_errors_never_leak_details(make_client: ClientFactory) -> None:
    client = make_client()

    async def explode(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("secret internal detail")

    client.app.state.service.create = explode  # type: ignore[attr-defined]
    response = client.post(f"{API}/sessions", json={"source": {"kind": "demo"}})

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "secret" not in response.text
    assert "Traceback" not in response.text
    assert response.headers["x-content-type-options"] == "nosniff"


def test_cors_allows_only_configured_origins(make_client: ClientFactory) -> None:
    client = make_client()
    preflight = {"Access-Control-Request-Method": "POST"}

    allowed = client.options(f"{API}/sessions", headers={"Origin": ALLOWED_ORIGIN, **preflight})
    denied = client.options(
        f"{API}/sessions", headers={"Origin": "https://evil.example", **preflight}
    )

    assert allowed.headers["access-control-allow-origin"] == ALLOWED_ORIGIN
    assert "access-control-allow-origin" not in denied.headers


# ---------------------------------------------------------------- sessions


def test_session_lifecycle_stream_events_and_delete(make_client: ClientFactory) -> None:
    client = make_client()

    info = create(client, {"kind": "demo"}, classes=["car"], confidence=0.4)
    session_id = info["session_id"]
    assert info["source_kind"] == "demo"
    assert info["links"]["stream"] == f"{API}/sessions/{session_id}/stream"

    with client.stream("GET", info["links"]["stream"]) as stream:
        assert stream.headers["content-type"].startswith("multipart/x-mixed-replace")
        first = next(stream.iter_bytes())
    assert first.startswith(b"--frame\r\nContent-Type: image/jpeg")
    assert b"\xff\xd8" in first

    wait_for_status(client, session_id, "finished")
    csv = client.get(info["links"]["events_csv"])
    assert csv.status_code == 200
    assert csv.headers["content-type"].startswith("text/csv")
    assert "attachment" in csv.headers["content-disposition"]
    lines = csv.text.strip().splitlines()
    assert lines[0].startswith("timestamp,event,track_id")
    assert ",line_crossed,1,car,out," in lines[1]  # moving right across a downward line

    assert client.delete(f"{API}/sessions/{session_id}").status_code == 204
    assert client.get(f"{API}/sessions/{session_id}").status_code == 404
    assert client.delete(f"{API}/sessions/{session_id}").status_code == 404


def test_websocket_streams_stats(make_client: ClientFactory) -> None:
    client = make_client()
    info = create(client, {"kind": "demo"})

    with client.websocket_connect(info["links"]["websocket"]) as ws:
        message = ws.receive_json()

    assert message["type"] == "stats"
    assert message["status"] in {"starting", "running", "finished"}
    assert set(message["counts"]) == {"in_total", "out_total", "in_by_class", "out_by_class"}


def test_websocket_rejects_foreign_origins(make_client: ClientFactory) -> None:
    client = make_client()
    info = create(client, {"kind": "demo"})

    with (
        pytest.raises(WebSocketDisconnect) as exc,
        client.websocket_connect(
            info["links"]["websocket"], headers={"Origin": "https://evil.example"}
        ),
    ):
        pass

    assert exc.value.code == 1008


def test_browser_camera_session_end_to_end(make_client: ClientFactory) -> None:
    client = make_client()
    info = create(client, {"kind": "browser"})
    session_id = info["session_id"]
    messages: list[dict[str, Any]] = []

    with client.websocket_connect(
        info["links"]["websocket"], headers={"Origin": ALLOWED_ORIGIN}
    ) as ws:
        for _ in range(8):
            ws.send_bytes(jpeg_frame())
            time.sleep(0.05)
        for _ in range(100):
            messages.append(ws.receive_json())
            if any(m["type"] == "event" for m in messages):
                break

    events = [m for m in messages if m["type"] == "event"]
    assert events, "the moving box should cross the line"
    assert events[0]["event"] == "line_crossed"
    assert events[0]["class_name"] == "car"
    # Closing the camera tab stops and removes the session.
    wait_until(lambda: client.get(f"{API}/sessions/{session_id}").status_code == 404)


def test_per_client_session_limit(make_client: ClientFactory) -> None:
    client = make_client(max_sessions_per_client=1)
    first = create(client, {"kind": "browser"})  # stays running until stopped

    second = client.post(f"{API}/sessions", json={"source": {"kind": "browser"}})

    assert second.status_code == 429
    assert second.json()["error"]["code"] == "too_many_sessions"
    client.delete(f"{API}/sessions/{first['session_id']}")
    assert client.post(f"{API}/sessions", json={"source": {"kind": "browser"}}).status_code == 201


def test_failing_session_reports_a_friendly_message(make_client: ClientFactory) -> None:
    client = make_client(builder_error=DetectorError("Could not load the detection model."))
    info = create(client, {"kind": "demo"})

    status = wait_for_status(client, info["session_id"], "failed")

    assert status["message"] == "Could not load the detection model."


def test_unexpected_session_failure_is_generic(make_client: ClientFactory) -> None:
    client = make_client(builder_error=RuntimeError("cuda kaboom at 0xdeadbeef"))
    info = create(client, {"kind": "demo"})

    status = wait_for_status(client, info["session_id"], "failed")

    assert "kaboom" not in status["message"]


def test_private_stream_urls_are_refused(make_client: ClientFactory) -> None:
    response = make_client().post(
        f"{API}/sessions", json={"source": {"kind": "stream", "url": "rtsp://127.0.0.1/live"}}
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "stream_not_allowed"


def test_missing_demo_video(make_client: ClientFactory, tmp_path: Path) -> None:
    client = make_client(demo_path=tmp_path / "missing.mp4")

    response = client.post(f"{API}/sessions", json={"source": {"kind": "demo"}})

    assert response.json()["error"]["code"] == "demo_unavailable"


# ----------------------------------------------------------------- uploads


def upload(client: TestClient, data: bytes, content_type: str = "video/mp4") -> Any:
    return client.post(f"{API}/uploads", content=data, headers={"Content-Type": content_type})


def test_upload_then_play_then_file_is_deleted(
    make_client: ClientFactory, synthetic_video: Path, tmp_path: Path
) -> None:
    client = make_client()

    response = upload(client, synthetic_video.read_bytes())

    assert response.status_code == 201, response.text
    body = response.json()
    assert (body["width"], body["height"]) == (320, 240)
    assert body["duration_seconds"] == pytest.approx(1.0)
    stored = list((tmp_path / "uploads").iterdir())
    assert len(stored) == 1
    assert body["upload_id"] in stored[0].name  # random server-side name, not the client's

    info = create(client, {"kind": "upload", "upload_id": body["upload_id"]})
    wait_for_status(client, info["session_id"], "finished")
    client.delete(f"{API}/sessions/{info['session_id']}")

    assert list((tmp_path / "uploads").iterdir()) == []
    reuse = client.post(
        f"{API}/sessions", json={"source": {"kind": "upload", "upload_id": body["upload_id"]}}
    )
    assert reuse.json()["error"]["code"] == "upload_not_found"


@pytest.mark.parametrize(
    ("data", "content_type", "status", "code"),
    [
        (b"\x00\x00\x00\x18ftypmp42", "image/png", 415, "unsupported_media_type"),
        (b"<html>not a video</html>", "video/mp4", 422, "not_a_video"),
        (b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 100, "video/mp4", 422, "not_a_video"),
        (b"", "video/mp4", 422, "empty_upload"),
    ],
    ids=["wrong-type", "wrong-signature", "undecodable", "empty"],
)
def test_bad_uploads_are_rejected_and_not_kept(
    make_client: ClientFactory,
    tmp_path: Path,
    data: bytes,
    content_type: str,
    status: int,
    code: str,
) -> None:
    response = upload(make_client(), data, content_type)

    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert list((tmp_path / "uploads").iterdir()) == []


def test_upload_size_limit(make_client: ClientFactory, tmp_path: Path) -> None:
    client = make_client(upload_max_bytes=1024 * 1024)

    response = upload(client, b"\x00\x00\x00\x18ftypmp42" + b"\x00" * (1024 * 1024))

    assert response.status_code == 413
    assert "1 MB" in response.json()["error"]["message"]
    assert list((tmp_path / "uploads").iterdir()) == []


def test_upload_rate_limit(make_client: ClientFactory, synthetic_video: Path) -> None:
    client = make_client(rate_limit_uploads="1/minute")

    first = upload(client, synthetic_video.read_bytes())
    second = upload(client, synthetic_video.read_bytes())

    assert first.status_code == 201
    assert second.status_code == 429
    assert second.json()["error"]["code"] == "rate_limited"
    assert int(second.headers["retry-after"]) > 0


def test_stop_completes_even_if_the_caller_is_cancelled(make_client: ClientFactory) -> None:
    """A disconnecting client can cancel the code that is stopping its session.

    The session must still leave the registry at once, release the camera and
    finish stopping in the background (the WebSocket clean-up relies on this).
    """
    client = make_client()
    info = create(client, {"kind": "browser"})
    service = client.app.state.service  # type: ignore[attr-defined]
    session = service.manager.get(info["session_id"])

    async def cancel_mid_stop() -> None:
        task = asyncio.create_task(service.stop(session.id))
        await asyncio.sleep(0)  # let it start, then cancel it like a disconnect would
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

    assert client.portal is not None
    client.portal.call(cancel_mid_stop)

    assert client.get(f"{API}/sessions/{session.id}").status_code == 404
    assert session.browser_source is not None
    assert session.browser_source.closed
    wait_until(lambda: session.status == "stopped")


def test_websocket_survives_rapid_reconnects(make_client: ClientFactory) -> None:
    """Regression: the test client cancels the handler right after closing.

    Clean-up used to await inside the cancelled handler, which let the
    cancellation escape in roughly 1 of 6 disconnects.
    """
    client = make_client(rate_limit_sessions="1000/minute", max_sessions_per_client=20)
    info = create(client, {"kind": "demo"})

    for _ in range(30):
        with client.websocket_connect(info["links"]["websocket"]) as ws:
            assert ws.receive_json()["type"] == "stats"

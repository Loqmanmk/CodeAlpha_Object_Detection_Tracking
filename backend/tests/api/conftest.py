"""Run the real app (middleware, lifespan, routes) with fake models."""

import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import cv2
import pytest
from fastapi.testclient import TestClient

from tests.fakes import FakeTracker, blank_frame
from tracker.config import AppConfig, PipelineConfig, RuntimeSettings
from tracker.core.domain import BBox, Detection, Frame
from tracker.core.pipeline import PipelineBuilder
from tracker.web.app import create_app
from tracker.web.settings import WebSettings

ALLOWED_ORIGIN = "http://dashboard.test"


class StepDetector:
    """One box whose centre moves right by ``step`` px per frame: crosses x=160 on frame 5."""

    def __init__(self, start: float = 100, step: float = 15) -> None:
        self.start, self.step, self.calls = start, step, 0

    def detect(self, frame: Frame) -> list[Detection]:
        x = self.start + self.step * self.calls
        self.calls += 1
        return [Detection(BBox(x - 10, 100, x + 10, 140), 0.9, 2, "car")]


def jpeg_frame(value: int = 90) -> bytes:
    ok, buffer = cv2.imencode(".jpg", blank_frame(320, 240, value))
    assert ok
    return buffer.tobytes()


type ClientFactory = Callable[..., TestClient]


@pytest.fixture
def make_client(tmp_path: Path, synthetic_video: Path) -> Iterator[ClientFactory]:
    """Build a started TestClient; keyword arguments override ``WebSettings``."""
    clients: list[TestClient] = []

    def factory(
        *,
        warmup: Callable[[], str] | None = None,
        builder_error: Exception | None = None,
        demo_path: Path | None = None,
        **web: Any,
    ) -> TestClient:
        pipeline = PipelineConfig.model_validate(
            {
                "source": {"path": str(demo_path or synthetic_video)},
                # Vertical line in the middle of the 320x240 frames.
                "analyzers": {"line_counter": {"start": [0.5, 0.0], "end": [0.5, 1.0]}},
            }
        )
        app_config = AppConfig(runtime=RuntimeSettings(), pipeline=pipeline)
        settings = WebSettings(
            **{
                "upload_dir": tmp_path / "uploads",
                "cors_origins": [ALLOWED_ORIGIN],
                "stats_interval_s": 0.1,
                # Tests poll quickly; only the rate-limit tests opt into tight limits.
                "rate_limit_default": "10000/minute",
                **web,
            }
        )

        def builder(config: PipelineConfig) -> PipelineBuilder:
            if builder_error is not None:
                raise builder_error
            return (
                PipelineBuilder.from_config(config, tmp_path)
                .with_detector(StepDetector())
                .with_tracker(FakeTracker())
            )

        app = create_app(
            app_config=app_config,
            web_settings=settings,
            builder_factory=builder,
            warmup=warmup or (lambda: "cpu"),
        )
        client = TestClient(app, raise_server_exceptions=False)
        client.__enter__()
        clients.append(client)
        if warmup is None:
            wait_until(lambda: client.get("/api/v1/ready").status_code == 200)
        return client

    yield factory
    for client in clients:
        client.__exit__(None, None, None)


def wait_until(condition: Callable[[], bool], timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return
        time.sleep(0.05)
    raise AssertionError("condition not met in time")


def wait_for_status(client: TestClient, session_id: str, *statuses: str) -> dict[str, Any]:
    result: dict[str, Any] = {}

    def check() -> bool:
        nonlocal result
        result = client.get(f"/api/v1/sessions/{session_id}").json()
        return result.get("status") in statuses

    wait_until(check)
    return result

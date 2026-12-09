import os
from pathlib import Path

import cv2
import numpy as np
import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = BACKEND_ROOT / "configs" / "default.yaml"


@pytest.fixture(autouse=True)
def _isolate_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep TRACKER_* variables from the container from leaking into tests."""
    for key in list(os.environ):
        if key.startswith("TRACKER_"):
            monkeypatch.delenv(key)


@pytest.fixture
def default_config_path() -> Path:
    return DEFAULT_CONFIG


@pytest.fixture
def write_yaml(tmp_path: Path):
    def _write(content: str) -> Path:
        path = tmp_path / "config.yaml"
        path.write_text(content, encoding="utf-8")
        return path

    return _write


@pytest.fixture(scope="session")
def synthetic_video(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A 10-frame, 320x240, 10 FPS clip with a white square moving right."""
    path = tmp_path_factory.mktemp("video") / "synthetic.mp4"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter.fourcc(*"mp4v"), 10.0, (320, 240))
    assert writer.isOpened()
    for i in range(10):
        frame = np.zeros((240, 320, 3), dtype=np.uint8)
        x = 10 + i * 20
        frame[100:140, x : x + 40] = 255
        writer.write(frame)
    writer.release()
    return path

from pathlib import Path

import cv2
import pytest
from typer.testing import CliRunner

from tests.fakes import FakeDetector
from tracker.cli import app
from tracker.config import DetectorConfig
from tracker.core.detectors import DetectorFactory
from tracker.core.registry import Registry

runner = CliRunner()


@pytest.fixture
def fake_detector_registry() -> object:
    """Swap the real YOLO builder for a fake one (no model download)."""
    original = DetectorFactory.registry
    registry: Registry[object] = Registry("detector")
    configs: list[DetectorConfig] = []

    def build(config: DetectorConfig, models_dir: Path) -> FakeDetector:
        configs.append(config)
        return FakeDetector()

    registry.register("yolo", build)
    DetectorFactory.registry = registry  # type: ignore[assignment]
    yield configs
    DetectorFactory.registry = original


def test_run_writes_an_annotated_video(
    synthetic_video: Path, tmp_path: Path, fake_detector_registry: list[DetectorConfig]
) -> None:
    output = tmp_path / "annotated.mp4"

    result = runner.invoke(
        app,
        [
            "run",
            "--source", str(synthetic_video),
            "--output", str(output),
            "--conf", "0.6",
            "--classes", "car, person",
            "--max-frames", "4",
        ],
    )  # fmt: skip

    assert result.exit_code == 0, result.output
    assert "Done: 4 frames" in result.output
    capture = cv2.VideoCapture(str(output))
    try:
        assert int(capture.get(cv2.CAP_PROP_FRAME_COUNT)) == 4
    finally:
        capture.release()
    detector_config = fake_detector_registry[0]
    assert detector_config.confidence == 0.6
    assert detector_config.classes == ["car", "person"]


def test_missing_video_gives_a_friendly_error(
    tmp_path: Path, fake_detector_registry: list[DetectorConfig]
) -> None:
    result = runner.invoke(app, ["run", "--source", str(tmp_path / "nope.mp4")])

    assert result.exit_code == 2
    assert "Video file not found" in result.output
    assert "Traceback" not in result.output


def test_invalid_class_is_rejected(
    synthetic_video: Path, fake_detector_registry: list[DetectorConfig]
) -> None:
    result = runner.invoke(app, ["run", "--source", str(synthetic_video), "--classes", "dragon"])

    assert result.exit_code == 2
    assert "unknown class" in result.output


def test_show_is_refused_in_headless_environments(
    synthetic_video: Path, fake_detector_registry: list[DetectorConfig]
) -> None:
    result = runner.invoke(app, ["run", "--source", str(synthetic_video), "--show"])

    assert result.exit_code == 2
    assert "outputs folder" in result.output


def test_run_writes_an_events_csv(
    synthetic_video: Path, tmp_path: Path, fake_detector_registry: list[DetectorConfig]
) -> None:
    events = tmp_path / "events.csv"

    result = runner.invoke(
        app,
        [
            "run",
            "--source", str(synthetic_video),
            "--output", str(tmp_path / "video.mp4"),
            "--events", str(events),
            "--max-frames", "3",
        ],
    )  # fmt: skip

    assert result.exit_code == 0, result.output
    assert events.read_text(encoding="utf-8").startswith("timestamp,event,track_id")
    assert "IN 0 / OUT 0" in result.output


def test_tracker_option_and_zone_summary(
    synthetic_video: Path, tmp_path: Path, fake_detector_registry: list[DetectorConfig]
) -> None:
    result = runner.invoke(
        app,
        [
            "run",
            "--source", str(synthetic_video),
            "--output", str(tmp_path / "video.mp4"),
            "--tracker", "sort",
            "--max-frames", "5",
        ],
    )  # fmt: skip

    assert result.exit_code == 0, result.output
    assert "with sort" in result.output
    assert "Zone parking:" in result.output


def test_unknown_tracker_is_rejected(
    synthetic_video: Path, fake_detector_registry: list[DetectorConfig]
) -> None:
    result = runner.invoke(app, ["run", "--source", str(synthetic_video), "--tracker", "magic"])

    assert result.exit_code == 2
    assert "Error" in result.output

from pathlib import Path

import pytest

from tracker.config import ConfigError, PipelineConfig, load_config, load_pipeline_config


def test_default_yaml_is_valid(default_config_path: Path) -> None:
    cfg = load_pipeline_config(default_config_path)

    assert cfg.detector.model == "yolo26n.pt"
    assert cfg.detector.fallback_model == "yolo11n.pt"
    assert cfg.tracker.name == "deepsort"
    assert cfg.detector.classes == ["person", "car"]
    assert cfg.analyzers.line_counter.start == (0.0, 0.6)
    assert cfg.rendering.line_color == (0, 215, 255)


def test_empty_yaml_falls_back_to_defaults(write_yaml) -> None:
    cfg = load_pipeline_config(write_yaml(""))

    assert cfg == PipelineConfig()


def test_env_overrides_yaml(default_config_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRACKER_DETECTOR__CONFIDENCE", "0.6")

    cfg = load_pipeline_config(default_config_path)

    assert cfg.detector.confidence == 0.6
    # Sibling values from YAML are kept (deep merge, not replace).
    assert cfg.detector.model == "yolo26n.pt"


def test_load_config_uses_env_config_path(write_yaml, monkeypatch: pytest.MonkeyPatch) -> None:
    path = write_yaml("detector:\n  confidence: 0.9\n")
    monkeypatch.setenv("TRACKER_CONFIG_PATH", str(path))
    monkeypatch.setenv("TRACKER_LOG_LEVEL", "DEBUG")

    app = load_config()

    assert app.pipeline.detector.confidence == 0.9
    assert app.runtime.log_level == "DEBUG"


@pytest.mark.parametrize(
    ("yaml_text", "expected_fragment"),
    [
        pytest.param("detector:\n  confidence: 1.5\n", "detector.confidence", id="conf>1"),
        pytest.param("detector:\n  classes: [dragon]\n", "unknown class", id="unknown-class"),
        pytest.param("detector:\n  image_size: 650\n", "detector.image_size", id="not-mult-32"),
        pytest.param("detector:\n  model: ../../etc/passwd\n", "detector.model", id="bad-model"),
        pytest.param("detecter:\n  confidence: 0.5\n", "detecter", id="typo-section"),
        pytest.param("tracker:\n  name: magic\n", "tracker.name", id="unknown-tracker"),
        pytest.param(
            "analyzers:\n  line_counter:\n    start: [0.5, 0.5]\n    end: [0.5, 0.5]\n",
            "different points",
            id="degenerate-line",
        ),
        pytest.param(
            "analyzers:\n  line_counter:\n    start: [1.2, 0.5]\n",
            "line_counter.start",
            id="line-out-of-range",
        ),
        pytest.param(
            "analyzers:\n  zone_dwell:\n    zones:\n"
            "      - id: a\n        polygon: [[0, 0], [1, 1]]\n",
            "polygon",
            id="zone-too-few-points",
        ),
        pytest.param(
            "source:\n  kind: stream\n  url: file:///etc/passwd\n", "stream URL", id="bad-scheme"
        ),
        pytest.param("source:\n  kind: stream\n", "source.url is required", id="stream-no-url"),
        pytest.param("rendering:\n  line_color: [0, 0, 300]\n", "line_color", id="bad-color"),
    ],
)
def test_invalid_values_fail_fast(write_yaml, yaml_text: str, expected_fragment: str) -> None:
    with pytest.raises(ConfigError, match="invalid configuration") as excinfo:
        load_pipeline_config(write_yaml(yaml_text))

    assert expected_fragment in str(excinfo.value)


def test_duplicate_classes_are_removed(write_yaml) -> None:
    cfg = load_pipeline_config(write_yaml("detector:\n  classes: [car, person, car]\n"))

    assert cfg.detector.classes == ["car", "person"]


def test_stream_url_with_allowed_scheme_is_accepted(write_yaml) -> None:
    cfg = load_pipeline_config(
        write_yaml("source:\n  kind: stream\n  url: rtsp://camera.local:554/live\n")
    )

    assert cfg.source.url == "rtsp://camera.local:554/live"


def test_missing_file_raises_config_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not found"):
        load_pipeline_config(tmp_path / "nope.yaml")


def test_non_mapping_yaml_raises_config_error(write_yaml) -> None:
    with pytest.raises(ConfigError, match="mapping"):
        load_pipeline_config(write_yaml("- just\n- a list\n"))


def test_malformed_yaml_raises_config_error(write_yaml) -> None:
    with pytest.raises(ConfigError, match="not valid YAML"):
        load_pipeline_config(write_yaml("detector: [unclosed\n"))


def test_invalid_env_setting_raises_config_error(
    default_config_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TRACKER_LOG_LEVEL", "LOUD")

    with pytest.raises(ConfigError, match="log_level"):
        load_config(default_config_path)


def test_config_is_immutable(default_config_path: Path) -> None:
    cfg = load_pipeline_config(default_config_path)

    with pytest.raises(ValueError, match="frozen"):
        cfg.detector.confidence = 0.1  # type: ignore[misc]

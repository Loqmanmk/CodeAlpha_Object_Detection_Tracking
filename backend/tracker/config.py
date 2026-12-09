"""Typed configuration loaded from YAML, overridable from the environment.

Two layers, following 12-factor:

* ``RuntimeSettings``: process-level settings (environment, logging, which
  YAML file to load). Environment variables only.
* ``PipelineConfig``: every pipeline parameter (thresholds, colours, line and
  zone coordinates, model names). Read from YAML; any value can be overridden
  with ``TRACKER_<SECTION>__<KEY>`` so containers can be tuned without
  rebuilding images.

Everything is validated at startup: a bad value stops the process with a
readable message instead of failing mid-stream.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Literal, Self
from urllib.parse import urlparse

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)

from tracker.core.coco import COCO_CLASS_SET

ENV_PREFIX = "TRACKER_"
DEFAULT_CONFIG_PATH = Path("configs/default.yaml")
ALLOWED_STREAM_SCHEMES = frozenset({"rtsp", "http", "https"})

type UnitFloat = Annotated[float, Field(ge=0.0, le=1.0)]
type NormalizedPoint = tuple[UnitFloat, UnitFloat]
"""A point in ``[0, 1]`` relative to frame width/height, so geometry is
independent of the input resolution."""
type ColorBGR = tuple[
    Annotated[int, Field(ge=0, le=255)],
    Annotated[int, Field(ge=0, le=255)],
    Annotated[int, Field(ge=0, le=255)],
]
type Identifier = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,31}$")]


class ConfigError(Exception):
    """Configuration is missing or invalid; raised once, at startup."""


class _StrictModel(BaseModel):
    """Reject unknown keys so a typo in YAML is an error, not a silent default."""

    model_config = ConfigDict(extra="forbid", frozen=True)


# ---------------------------------------------------------------- sections


class SourceConfig(_StrictModel):
    """Where frames come from and how they are pre-processed."""

    kind: Literal["file", "browser", "stream", "webcam"] = "file"
    path: Path | None = Path("samples/demo.mp4")
    url: Annotated[str, Field(max_length=2048)] | None = None
    device_index: Annotated[int, Field(ge=0, le=16)] = 0
    resize_width: Annotated[int, Field(ge=160, le=3840)] | None = 640
    frame_skip: Annotated[int, Field(ge=0, le=30)] = 0

    @field_validator("url")
    @classmethod
    def _check_url_scheme(cls, value: str | None) -> str | None:
        if value is None:
            return None
        parsed = urlparse(value)
        if parsed.scheme not in ALLOWED_STREAM_SCHEMES or not parsed.netloc:
            msg = f"stream URL must use one of {sorted(ALLOWED_STREAM_SCHEMES)} and include a host"
            raise ValueError(msg)
        return value

    @model_validator(mode="after")
    def _check_required_for_kind(self) -> Self:
        if self.kind == "file" and self.path is None:
            msg = "source.path is required when source.kind is 'file'"
            raise ValueError(msg)
        if self.kind == "stream" and self.url is None:
            msg = "source.url is required when source.kind is 'stream'"
            raise ValueError(msg)
        return self


class DetectorConfig(_StrictModel):
    """Object detector settings. ``classes: []`` means every COCO class."""

    name: Literal["yolo"] = "yolo"
    model: Annotated[str, Field(pattern=r"^[A-Za-z0-9_.-]{1,64}\.pt$")] = "yolo26n.pt"
    fallback_model: Annotated[str, Field(pattern=r"^[A-Za-z0-9_.-]{1,64}\.pt$")] | None = (
        "yolo11n.pt"
    )
    confidence: UnitFloat = 0.35
    iou: UnitFloat = 0.5
    classes: Annotated[list[str], Field(max_length=80)] = ["person", "car"]
    device: Literal["cpu", "cuda", "auto"] = "cpu"
    image_size: Annotated[int, Field(ge=160, le=1280, multiple_of=32)] = 640
    warmup: bool = True

    @field_validator("classes")
    @classmethod
    def _check_classes(cls, value: list[str]) -> list[str]:
        unknown = sorted(set(value) - COCO_CLASS_SET)
        if unknown:
            msg = f"unknown class name(s): {unknown}; use COCO class names"
            raise ValueError(msg)
        return list(dict.fromkeys(value))  # de-duplicate, keep order


class DeepSortConfig(_StrictModel):
    """Deep SORT hyper-parameters (see deep-sort-realtime docs)."""

    max_age: Annotated[int, Field(ge=1, le=300)] = 30
    n_init: Annotated[int, Field(ge=1, le=30)] = 3
    max_iou_distance: UnitFloat = 0.7
    max_cosine_distance: UnitFloat = 0.2
    nn_budget: Annotated[int, Field(ge=1, le=1000)] | None = 100
    embedder: Literal["mobilenet"] = "mobilenet"
    half_precision: bool = False


class SortConfig(_StrictModel):
    """SORT: Kalman motion model + IoU matching, no appearance (fastest)."""

    max_age: Annotated[int, Field(ge=1, le=300)] = 30
    min_hits: Annotated[int, Field(ge=1, le=30)] = 3
    iou_threshold: UnitFloat = 0.3


class ByteTrackConfig(_StrictModel):
    """ByteTrack (ultralytics implementation): two-stage matching by score.

    The second stage uses low-confidence detections, so it only helps when
    ``detector.confidence`` is set at or below ``track_low_thresh``.
    """

    track_high_thresh: UnitFloat = 0.25
    track_low_thresh: UnitFloat = 0.1
    new_track_thresh: UnitFloat = 0.25
    track_buffer: Annotated[int, Field(ge=1, le=300)] = 30
    match_thresh: UnitFloat = 0.8
    fuse_score: bool = True


type TrackerName = Literal["deepsort", "sort", "bytetrack"]


class TrackerConfig(_StrictModel):
    """Which tracking strategy to use and the parameters of each."""

    name: TrackerName = "deepsort"
    deepsort: DeepSortConfig = DeepSortConfig()
    sort: SortConfig = SortConfig()
    bytetrack: ByteTrackConfig = ByteTrackConfig()

    @property
    def max_age(self) -> int:
        """Frames the selected tracker keeps a lost object's identity."""
        match self.name:
            case "deepsort":
                return self.deepsort.max_age
            case "sort":
                return self.sort.max_age
            case "bytetrack":
                return self.bytetrack.track_buffer


class LineCounterConfig(_StrictModel):
    """Counting line in normalised coordinates.

    Direction convention: walking along the line from ``start`` to ``end``,
    an object moving from the left side to the right side counts as ``in``.
    """

    enabled: bool = True
    id: Identifier = "main"
    start: NormalizedPoint = (0.0, 0.6)
    end: NormalizedPoint = (1.0, 0.6)

    @model_validator(mode="after")
    def _check_not_degenerate(self) -> Self:
        if self.start == self.end:
            msg = "counting line start and end must be different points"
            raise ValueError(msg)
        return self


class ZoneConfig(_StrictModel):
    """A polygon zone in normalised coordinates."""

    id: Identifier
    polygon: Annotated[list[NormalizedPoint], Field(min_length=3, max_length=32)]


class ZoneDwellConfig(_StrictModel):
    """Zone dwell-time analytics (optional)."""

    enabled: bool = False
    zones: Annotated[list[ZoneConfig], Field(max_length=8)] = []

    @field_validator("zones")
    @classmethod
    def _check_unique_ids(cls, value: list[ZoneConfig]) -> list[ZoneConfig]:
        ids = [zone.id for zone in value]
        if len(ids) != len(set(ids)):
            msg = "zone ids must be unique"
            raise ValueError(msg)
        return value


class AnalyzersConfig(_StrictModel):
    """All analyzers; each can be toggled independently."""

    line_counter: LineCounterConfig = LineCounterConfig()
    zone_dwell: ZoneDwellConfig = ZoneDwellConfig()


class RenderingConfig(_StrictModel):
    """Annotation style. Colours are BGR, as OpenCV expects."""

    box_thickness: Annotated[int, Field(ge=1, le=8)] = 2
    font_scale: Annotated[float, Field(ge=0.3, le=2.0)] = 0.5
    trail_length: Annotated[int, Field(ge=0, le=200)] = 30
    show_confidence: bool = True
    show_fps: bool = True
    fps_window: Annotated[int, Field(ge=1, le=300)] = 30
    palette_seed: int = 42
    line_color: ColorBGR = (0, 215, 255)
    zone_color: ColorBGR = (255, 160, 0)
    text_color: ColorBGR = (255, 255, 255)


class OutputConfig(_StrictModel):
    """Where and how annotated videos are written."""

    dir: Path = Path("outputs")
    codec: Literal["mp4v", "avc1", "XVID"] = "mp4v"


# ---------------------------------------------------------------- roots


class RuntimeSettings(BaseSettings):
    """Process-level settings, read from environment variables only."""

    model_config = SettingsConfigDict(env_prefix=ENV_PREFIX, extra="ignore", frozen=True)

    env: Literal["development", "production", "test"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_json: bool = True
    config_path: Path = DEFAULT_CONFIG_PATH
    models_dir: Path = Path(".models")
    """Where model weights are cached (a named volume in Docker)."""


class PipelineConfig(BaseSettings):
    """Every pipeline parameter. YAML provides values, the environment overrides them."""

    model_config = SettingsConfigDict(
        env_prefix=ENV_PREFIX,
        env_nested_delimiter="__",
        extra="forbid",
        frozen=True,
    )

    source: SourceConfig = SourceConfig()
    detector: DetectorConfig = DetectorConfig()
    tracker: TrackerConfig = TrackerConfig()
    analyzers: AnalyzersConfig = AnalyzersConfig()
    rendering: RenderingConfig = RenderingConfig()
    output: OutputConfig = OutputConfig()

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """Give environment variables priority over YAML (passed as init kwargs)."""
        return (env_settings, init_settings)


@dataclass(frozen=True, slots=True)
class AppConfig:
    """The fully validated configuration handed to the rest of the app."""

    runtime: RuntimeSettings
    pipeline: PipelineConfig


# ---------------------------------------------------------------- loading


def _format_validation_error(error: ValidationError) -> str:
    lines = []
    for item in error.errors():
        location = ".".join(str(part) for part in item["loc"]) or "<root>"
        lines.append(f"  - {location}: {item['msg']}")
    return "\n".join(lines)


def _read_yaml(path: Path) -> Mapping[str, Any]:
    if not path.is_file():
        msg = f"config file not found: {path}"
        raise ConfigError(msg)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        msg = f"config file is not valid YAML: {path}"
        raise ConfigError(msg) from exc
    if data is None:
        return {}
    if not isinstance(data, dict):
        msg = f"config file must contain a mapping at the top level: {path}"
        raise ConfigError(msg)
    return data


def load_pipeline_config(path: Path) -> PipelineConfig:
    """Load and validate a pipeline YAML file, applying environment overrides."""
    data = _read_yaml(path)
    try:
        return PipelineConfig(**data)
    except ValidationError as exc:
        msg = f"invalid configuration in {path}:\n{_format_validation_error(exc)}"
        raise ConfigError(msg) from exc


def load_config(config_path: Path | None = None) -> AppConfig:
    """Build the application config; fails fast with a readable ``ConfigError``.

    ``config_path`` wins over ``TRACKER_CONFIG_PATH`` so the CLI can point at
    another file without touching the environment.
    """
    try:
        runtime = RuntimeSettings()
    except ValidationError as exc:
        msg = f"invalid environment settings:\n{_format_validation_error(exc)}"
        raise ConfigError(msg) from exc
    pipeline = load_pipeline_config(config_path or runtime.config_path)
    return AppConfig(runtime=runtime, pipeline=pipeline)

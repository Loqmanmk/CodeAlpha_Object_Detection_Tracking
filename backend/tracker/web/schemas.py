"""Request and response models for the HTTP and WebSocket API."""

from collections.abc import Mapping
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from tracker.core.coco import COCO_CLASS_SET
from tracker.core.domain import Event, LineCrossed, ZoneEntered, ZoneExited

type SessionStatus = Literal["starting", "running", "finished", "failed", "stopped"]
type SourceKind = Literal["demo", "upload", "stream", "browser"]

HEX_ID = r"^[0-9a-f]{32}$"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# ------------------------------------------------------------------ input


class DemoSourceIn(_Strict):
    """The sample video configured on the server."""

    kind: Literal["demo"]


class UploadSourceIn(_Strict):
    """A video previously sent to ``POST /uploads``."""

    kind: Literal["upload"]
    upload_id: Annotated[str, Field(pattern=HEX_ID)]


class StreamSourceIn(_Strict):
    """A network camera or stream (rtsp, http or https only)."""

    kind: Literal["stream"]
    url: Annotated[str, Field(min_length=8, max_length=2048)]


class BrowserSourceIn(_Strict):
    """The user's own camera, sent as JPEG frames over the WebSocket."""

    kind: Literal["browser"]


SourceIn = Annotated[
    DemoSourceIn | UploadSourceIn | StreamSourceIn | BrowserSourceIn,
    Field(discriminator="kind"),
]


class SessionCreate(_Strict):
    """Start a processing session. Omitted values use the server defaults."""

    source: SourceIn
    classes: Annotated[list[str], Field(max_length=80)] | None = None
    confidence: Annotated[float, Field(ge=0.05, le=0.95)] | None = None
    tracker: Literal["deepsort", "sort", "bytetrack"] | None = None

    @field_validator("classes")
    @classmethod
    def _known_classes(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        if not set(value) <= COCO_CLASS_SET:
            msg = "contains unknown class names; use COCO class names"
            raise ValueError(msg)
        return list(dict.fromkeys(value))


# ----------------------------------------------------------------- output


class SessionLinks(BaseModel):
    """Where to watch and follow a session."""

    stream: str
    websocket: str
    events_csv: str


class SessionInfo(BaseModel):
    """A session and its current state."""

    session_id: str
    status: SessionStatus
    source_kind: SourceKind
    created_at: datetime
    message: str | None = None
    links: SessionLinks


class UploadInfo(BaseModel):
    """A stored upload, ready to be used as a session source."""

    upload_id: str
    size_bytes: int
    width: int
    height: int
    duration_seconds: float | None
    expires_in_seconds: int


class HealthInfo(BaseModel):
    """Liveness plus model status."""

    status: Literal["ok"] = "ok"
    model_loaded: bool
    device: str
    version: str


class ReadyInfo(BaseModel):
    """Readiness: the detection model is loaded."""

    status: Literal["ready"] = "ready"


# ------------------------------------------------------- WebSocket payloads


class Counts(BaseModel):
    """Line-crossing totals."""

    in_total: int = 0
    out_total: int = 0
    in_by_class: dict[str, int] = Field(default_factory=dict)
    out_by_class: dict[str, int] = Field(default_factory=dict)


class ZoneLive(BaseModel):
    """Time spent in one zone."""

    zone_id: str
    inside: int = 0
    visits: int = 0
    avg_dwell_s: float = 0.0
    max_dwell_s: float = 0.0


class LiveStats(BaseModel):
    """Sent every ``stats_interval_s`` over the WebSocket."""

    type: Literal["stats"] = "stats"
    status: SessionStatus
    message: str | None = None
    fps: float = 0.0
    frames: int = 0
    active_tracks: int = 0
    unique_tracks: int = 0
    position_s: float = 0.0
    """Where processing is in the source: video time for files, time since start for live."""
    counts: Counts = Field(default_factory=Counts)
    zones: list[ZoneLive] = Field(default_factory=list)


class LiveEvent(BaseModel):
    """Sent as soon as an analyzer publishes an event."""

    type: Literal["event"] = "event"
    event: Literal["line_crossed", "zone_entered", "zone_exited"]
    track_id: int
    class_name: str
    timestamp: float
    direction: Literal["in", "out"] | None = None
    line_id: str | None = None
    zone_id: str | None = None
    dwell_seconds: float | None = None


def counts_from_stats(stats: Mapping[str, int | float]) -> Counts:
    """Turn flat analyzer stats (``line_counter.in.car``) into structured counts."""
    prefix = "line_counter."
    in_by_class: dict[str, int] = {}
    out_by_class: dict[str, int] = {}
    for key, value in stats.items():
        if not key.startswith(prefix):
            continue
        name = key.removeprefix(prefix)
        if name.startswith("in."):
            in_by_class[name.removeprefix("in.")] = int(value)
        elif name.startswith("out."):
            out_by_class[name.removeprefix("out.")] = int(value)
    return Counts(
        in_total=int(stats.get(prefix + "in", 0)),
        out_total=int(stats.get(prefix + "out", 0)),
        in_by_class=in_by_class,
        out_by_class=out_by_class,
    )


def zones_from_stats(stats: Mapping[str, int | float]) -> list[ZoneLive]:
    """Turn flat stats (``zone_dwell.parking.inside``) into one entry per zone."""
    prefix = "zone_dwell."
    fields: dict[str, dict[str, float]] = {}
    for key, value in stats.items():
        if not key.startswith(prefix):
            continue
        zone_id, _, metric = key.removeprefix(prefix).rpartition(".")
        if zone_id and metric in ZoneLive.model_fields:
            fields.setdefault(zone_id, {})[metric] = value
    return [
        ZoneLive.model_validate({"zone_id": zone_id, **values})
        for zone_id, values in fields.items()
    ]


def live_event(event: Event) -> LiveEvent:
    """Domain event -> WebSocket payload."""
    match event:
        case LineCrossed():
            return LiveEvent(
                event="line_crossed",
                track_id=event.track_id,
                class_name=event.class_name,
                timestamp=event.timestamp,
                direction=event.direction,
                line_id=event.line_id,
            )
        case ZoneEntered():
            return LiveEvent(
                event="zone_entered",
                track_id=event.track_id,
                class_name=event.class_name,
                timestamp=event.timestamp,
                zone_id=event.zone_id,
            )
        case ZoneExited():
            return LiveEvent(
                event="zone_exited",
                track_id=event.track_id,
                class_name=event.class_name,
                timestamp=event.timestamp,
                zone_id=event.zone_id,
                dwell_seconds=event.dwell_seconds,
            )

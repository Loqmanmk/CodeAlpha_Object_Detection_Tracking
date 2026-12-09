"""Small structural interfaces (Protocols) for every pipeline stage.

Interface Segregation: each Protocol exposes the one capability its consumer
needs. Concrete classes never inherit from these; they just match the shape,
so third-party adapters stay decoupled from our code.

Pipeline: VideoSource -> Detector -> Tracker -> Analyzers -> Renderer -> Sinks
"""

from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from types import TracebackType
from typing import Protocol, Self, runtime_checkable

from tracker.core.domain import (
    Detection,
    Event,
    Frame,
    FrameInfo,
    LineOverlay,
    Point,
    Track,
    VideoFrame,
    ZoneOverlay,
)


@runtime_checkable
class VideoSource(Protocol):
    """Produces frames; owns (and must release) the underlying capture device."""

    @property
    def fps(self) -> float | None:
        """Native frame rate if known (files, some streams), else ``None``."""
        ...

    def frames(self) -> Iterator[VideoFrame]:
        """Yield frames until the source is exhausted or closed."""
        ...

    def close(self) -> None:
        """Release the device or file. Must be idempotent."""
        ...

    def __enter__(self) -> Self: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None: ...


@runtime_checkable
class Detector(Protocol):
    """Strategy: finds objects in a single frame."""

    def detect(self, frame: Frame) -> list[Detection]:
        """Return detections in pixel ``xyxy`` coordinates of ``frame``."""
        ...


@runtime_checkable
class Warmable(Protocol):
    """Optional capability: components with a slow first call can pre-heat."""

    def warmup(self) -> None:
        """Run a dummy inference so the first real frame is not slow."""
        ...


@runtime_checkable
class Tracker(Protocol):
    """Strategy: assigns persistent identities to detections across frames."""

    def update(self, detections: Sequence[Detection], frame: Frame) -> list[Track]:
        """Advance one frame and return the currently confirmed tracks."""
        ...

    def reset(self) -> None:
        """Forget every track (e.g. when the source changes)."""
        ...


type EventHandler = Callable[[Event], None]


@runtime_checkable
class EventPublisher(Protocol):
    """The publishing half of the event bus, injected into analyzers."""

    def publish(self, event: Event) -> None:
        """Deliver ``event`` to every interested subscriber."""
        ...


@runtime_checkable
class Analyzer(Protocol):
    """Computes metrics from tracks and publishes events. Never draws."""

    @property
    def name(self) -> str:
        """Stable identifier used in stats payloads and config."""
        ...

    def process(self, tracks: Sequence[Track], frame: FrameInfo) -> None:
        """Update internal state with the tracks visible in this frame."""
        ...

    def stats(self) -> Mapping[str, int | float]:
        """Return current aggregate metrics (counts, dwell times...)."""
        ...


@runtime_checkable
class LineOverlayProvider(Protocol):
    """Optional capability: an analyzer that wants its line drawn on the video."""

    def line_overlay(self) -> LineOverlay:
        """Return the line geometry and current counts (data only, no drawing)."""
        ...


@runtime_checkable
class ZoneOverlayProvider(Protocol):
    """Optional capability: an analyzer that wants its zones drawn on the video."""

    def zone_overlays(self) -> Sequence[ZoneOverlay]:
        """Return zone geometry and live dwell times (data only, no drawing)."""
        ...


@runtime_checkable
class EventSink(Protocol):
    """Consumes events (CSV logger, WebSocket broadcaster, alerts...)."""

    def handle(self, event: Event) -> None:
        """React to one event. Must be quick: it runs on the pipeline thread."""
        ...

    def close(self) -> None:
        """Flush and release resources. Must be idempotent."""
        ...


@dataclass(frozen=True, slots=True)
class RenderContext:
    """Everything besides tracks that the renderer may overlay on a frame."""

    fps: float = 0.0
    stats: Mapping[str, int | float] = field(default_factory=dict)
    detections: Sequence[Detection] = ()
    """Raw detections to draw when no tracker is configured (detection-only mode)."""
    trails: Mapping[int, Sequence[Point]] = field(default_factory=dict)
    """Recent anchor points per track id, oldest first."""
    lines: Sequence[LineOverlay] = ()
    """Counting lines to draw, with their current totals."""
    zones: Sequence[ZoneOverlay] = ()
    """Zones to draw, with who is inside and for how long."""


@runtime_checkable
class Renderer(Protocol):
    """Draws annotations. The only stage allowed to touch pixels."""

    def render(self, frame: Frame, tracks: Sequence[Track], context: RenderContext) -> Frame:
        """Return an annotated copy of ``frame``."""
        ...


@runtime_checkable
class FrameSink(Protocol):
    """Consumes annotated frames (window, video file, MJPEG stream...)."""

    def write(self, frame: Frame) -> None:
        """Accept one annotated frame. Must not block the pipeline for long."""
        ...

    def close(self) -> None:
        """Flush and release resources. Must be idempotent."""
        ...

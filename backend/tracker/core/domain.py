"""Domain model shared by every pipeline stage.

All stages speak these small immutable types instead of library-specific
objects (ultralytics results, deep-sort tracks...). Adapters convert at the
edges, which is what lets detectors and trackers be swapped freely.

Coordinates are always pixel ``xyxy`` in the frame being processed.
"""

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

import numpy as np
import numpy.typing as npt

type Frame = npt.NDArray[np.uint8]
"""A BGR image as produced by OpenCV, shape ``(height, width, 3)``."""

type Direction = Literal["in", "out"]


@dataclass(frozen=True, slots=True)
class Point:
    """A 2-D point in pixel coordinates."""

    x: float
    y: float


@dataclass(frozen=True, slots=True)
class BBox:
    """Axis-aligned bounding box in pixel ``xyxy`` format.

    Validation lives here so that a malformed box from any detector fails at
    the adapter boundary instead of silently corrupting tracking downstream.
    """

    x1: float
    y1: float
    x2: float
    y2: float

    def __post_init__(self) -> None:
        values = (self.x1, self.y1, self.x2, self.y2)
        if not all(math.isfinite(v) for v in values):
            msg = f"BBox coordinates must be finite, got {values}"
            raise ValueError(msg)
        if self.x2 < self.x1 or self.y2 < self.y1:
            msg = f"BBox must satisfy x1<=x2 and y1<=y2, got {values}"
            raise ValueError(msg)

    @classmethod
    def from_xywh(cls, x: float, y: float, w: float, h: float) -> BBox:
        """Build from top-left corner plus size (the format Deep SORT uses)."""
        return cls(x, y, x + w, y + h)

    @property
    def width(self) -> float:
        """Box width in pixels."""
        return self.x2 - self.x1

    @property
    def height(self) -> float:
        """Box height in pixels."""
        return self.y2 - self.y1

    @property
    def area(self) -> float:
        """Box area in square pixels."""
        return self.width * self.height

    @property
    def center(self) -> Point:
        """Geometric centre of the box."""
        return Point((self.x1 + self.x2) / 2, (self.y1 + self.y2) / 2)

    @property
    def bottom_center(self) -> Point:
        """Bottom-centre point: approximates where an object touches the ground.

        Using the feet rather than the centre makes line and zone analytics
        behave as a viewer expects for people and vehicles.
        """
        return Point((self.x1 + self.x2) / 2, self.y2)

    def to_xywh(self) -> tuple[float, float, float, float]:
        """Return ``(left, top, width, height)``."""
        return (self.x1, self.y1, self.width, self.height)

    def to_int_xyxy(self) -> tuple[int, int, int, int]:
        """Return rounded integer corners, ready for drawing."""
        return (round(self.x1), round(self.y1), round(self.x2), round(self.y2))

    def clip(self, width: int, height: int) -> BBox:
        """Clamp the box to the frame so drawing and cropping never go out of bounds."""
        return BBox(
            min(max(self.x1, 0.0), float(width)),
            min(max(self.y1, 0.0), float(height)),
            min(max(self.x2, 0.0), float(width)),
            min(max(self.y2, 0.0), float(height)),
        )

    def iou(self, other: BBox) -> float:
        """Intersection over union with another box, in ``[0, 1]``."""
        ix = max(0.0, min(self.x2, other.x2) - max(self.x1, other.x1))
        iy = max(0.0, min(self.y2, other.y2) - max(self.y1, other.y1))
        inter = ix * iy
        union = self.area + other.area - inter
        return inter / union if union > 0 else 0.0


def _check_confidence(value: float) -> None:
    if not 0.0 <= value <= 1.0:
        msg = f"confidence must be within [0, 1], got {value}"
        raise ValueError(msg)


@dataclass(frozen=True, slots=True)
class Detection:
    """One object found in one frame, before any identity is assigned."""

    bbox: BBox
    confidence: float
    class_id: int
    class_name: str

    def __post_init__(self) -> None:
        _check_confidence(self.confidence)


@dataclass(frozen=True, slots=True)
class Track:
    """An object with a persistent identity across frames."""

    track_id: int
    bbox: BBox
    class_name: str
    confidence: float

    def __post_init__(self) -> None:
        _check_confidence(self.confidence)


@dataclass(frozen=True, slots=True)
class VideoFrame:
    """A frame plus the metadata analytics need (index and capture time)."""

    index: int
    timestamp: float
    image: Frame

    @property
    def width(self) -> int:
        """Frame width in pixels."""
        return int(self.image.shape[1])

    @property
    def height(self) -> int:
        """Frame height in pixels."""
        return int(self.image.shape[0])

    @property
    def info(self) -> FrameInfo:
        """Metadata only, for stages that must not touch pixels (analyzers)."""
        return FrameInfo(self.index, self.timestamp, self.width, self.height)


@dataclass(frozen=True, slots=True)
class FrameInfo:
    """Frame metadata without the image: what analyzers are allowed to see."""

    index: int
    timestamp: float
    width: int
    height: int


@dataclass(frozen=True, slots=True)
class LineOverlay:
    """What the renderer needs to draw a counting line and its totals.

    Coordinates are normalised to ``[0, 1]`` like the configuration.
    """

    line_id: str
    start: Point
    end: Point
    in_count: int
    out_count: int


@dataclass(frozen=True, slots=True)
class ZoneOverlay:
    """What the renderer needs to draw a zone and the time spent in it.

    ``polygon`` is normalised to ``[0, 1]``; ``dwell_by_track`` maps each track
    currently inside to its seconds in the zone so far.
    """

    zone_id: str
    polygon: tuple[Point, ...]
    inside: int
    dwell_by_track: Mapping[int, float]


# ---------------------------------------------------------------- events


@dataclass(frozen=True, slots=True)
class LineCrossed:
    """A tracked object crossed a counting line."""

    track_id: int
    class_name: str
    direction: Direction
    timestamp: float
    line_id: str = "default"


@dataclass(frozen=True, slots=True)
class ZoneEntered:
    """A tracked object entered a zone."""

    track_id: int
    class_name: str
    zone_id: str
    timestamp: float


@dataclass(frozen=True, slots=True)
class ZoneExited:
    """A tracked object left a zone after spending ``dwell_seconds`` inside."""

    track_id: int
    class_name: str
    zone_id: str
    timestamp: float
    dwell_seconds: float


type Event = LineCrossed | ZoneEntered | ZoneExited
"""Every event an analyzer can publish on the event bus."""

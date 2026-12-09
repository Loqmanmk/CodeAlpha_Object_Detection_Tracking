"""ByteTrack, through ultralytics' implementation (Adapter).

ByteTrack (Zhang et al., 2022) matches high-confidence detections first, then
tries to recover lost tracks with low-confidence ones, so a briefly occluded
person keeps their ID. We reuse the maintained ultralytics implementation and
only adapt the formats: our ``Detection`` list in, our ``Track`` list out.
"""

from collections.abc import Sequence
from types import SimpleNamespace
from typing import Any, Self

import numpy as np
import numpy.typing as npt

from tracker.config import ByteTrackConfig
from tracker.core.domain import BBox, Detection, Frame, Track

type Array = npt.NDArray[np.float32]


class DetectionBatch:
    """The small "Results-like" object ByteTrack expects.

    It reads ``conf``, ``cls`` and centre-based ``xywh`` arrays and filters
    them with boolean masks.
    """

    def __init__(self, xyxy: Array, conf: Array, cls: Array) -> None:
        self.xyxy = xyxy
        self.conf = conf
        self.cls = cls

    @classmethod
    def from_detections(cls, detections: Sequence[Detection]) -> Self:
        """Pack our detections into arrays (row order = detection index)."""
        xyxy = np.array(
            [[d.bbox.x1, d.bbox.y1, d.bbox.x2, d.bbox.y2] for d in detections], dtype=np.float32
        ).reshape(-1, 4)
        conf = np.array([d.confidence for d in detections], dtype=np.float32)
        classes = np.array([d.class_id for d in detections], dtype=np.float32)
        return cls(xyxy, conf, classes)

    @property
    def xywh(self) -> Array:
        """Centre x, centre y, width, height."""
        width = self.xyxy[:, 2] - self.xyxy[:, 0]
        height = self.xyxy[:, 3] - self.xyxy[:, 1]
        return np.stack(
            [self.xyxy[:, 0] + width / 2, self.xyxy[:, 1] + height / 2, width, height], axis=1
        )

    def __len__(self) -> int:
        return len(self.conf)

    def __getitem__(self, mask: npt.NDArray[np.bool_]) -> DetectionBatch:
        return DetectionBatch(self.xyxy[mask], self.conf[mask], self.cls[mask])


def tracks_from_rows(
    rows: npt.NDArray[np.floating[Any]], detections: Sequence[Detection], width: int, height: int
) -> list[Track]:
    """Adapt ByteTrack rows ``[x1, y1, x2, y2, id, score, cls, idx]`` to ``list[Track]``."""
    tracks: list[Track] = []
    if rows.size == 0:
        return tracks
    for row in np.asarray(rows, dtype=np.float64).reshape(-1, 8):
        x1, y1, x2, y2, track_id, score, _cls, idx = (float(v) for v in row)
        index = int(idx)
        class_name = detections[index].class_name if 0 <= index < len(detections) else "object"
        bbox = BBox(min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)).clip(width, height)
        tracks.append(Track(int(track_id), bbox, class_name, min(max(score, 0.0), 1.0)))
    return tracks


class ByteTrackTracker:
    """Strategy: ByteTrack tracking, matching the ``Tracker`` protocol."""

    def __init__(self, config: ByteTrackConfig) -> None:
        self._config = config
        self._tracker = self._create()

    def _create(self) -> Any:
        from ultralytics.trackers.byte_tracker import BYTETracker  # noqa: PLC0415 - heavy

        tracker_class: Any = BYTETracker  # untyped third-party class
        return tracker_class(SimpleNamespace(**self._config.model_dump()))

    def update(self, detections: Sequence[Detection], frame: Frame) -> list[Track]:
        """Advance one frame and return the confirmed, currently matched tracks."""
        rows = self._tracker.update(DetectionBatch.from_detections(detections))
        height, width = frame.shape[:2]
        return tracks_from_rows(np.asarray(rows), detections, width, height)

    def reset(self) -> None:
        """Forget all tracks; IDs restart."""
        self._tracker = self._create()

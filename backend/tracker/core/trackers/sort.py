"""SORT: Simple Online and Realtime Tracking (Bewley et al., 2016).

A constant-velocity Kalman filter predicts where each object moves; new
detections are matched to predictions by IoU with the Hungarian algorithm.
No appearance model, so it is the fastest tracker here, but IDs are more
likely to switch when objects cross or hide behind each other. It is the
baseline the README benchmark compares Deep SORT against.

Unlike the original, matching is class-aware: a person can never inherit a
car's ID.
"""

from collections.abc import Sequence

import numpy as np
import numpy.typing as npt
from scipy.optimize import linear_sum_assignment

from tracker.config import SortConfig
from tracker.core.domain import BBox, Detection, Frame, Track

type Vector = npt.NDArray[np.float64]

# State x = [cx, cy, s, r, vcx, vcy, vs]: centre, area, aspect ratio and velocities.
_F = np.eye(7)
_F[0, 4] = _F[1, 5] = _F[2, 6] = 1.0
_H = np.eye(4, 7)
_R = np.diag([1.0, 1.0, 10.0, 10.0])
_Q = np.diag([1.0, 1.0, 1.0, 1.0, 0.01, 0.01, 0.0001])
_P0 = np.diag([10.0, 10.0, 10.0, 10.0, 10_000.0, 10_000.0, 10_000.0])


def _to_z(box: BBox) -> Vector:
    width, height = max(box.width, 1e-6), max(box.height, 1e-6)
    return np.array([box.center.x, box.center.y, width * height, width / height])


def _to_bbox(x: Vector) -> BBox:
    area, ratio = max(float(x[2]), 1e-6), max(float(x[3]), 1e-6)
    width = float(np.sqrt(area * ratio))
    height = area / width
    cx, cy = float(x[0]), float(x[1])
    return BBox(cx - width / 2, cy - height / 2, cx + width / 2, cy + height / 2)


def iou_matrix(a: Sequence[BBox], b: Sequence[BBox]) -> npt.NDArray[np.float64]:
    """Pairwise IoU between two lists of boxes."""
    return np.array([[box_a.iou(box_b) for box_b in b] for box_a in a], dtype=np.float64).reshape(
        len(a), len(b)
    )


class _KalmanTrack:
    """One object: its Kalman state plus bookkeeping."""

    def __init__(self, track_id: int, detection: Detection) -> None:
        self.track_id = track_id
        self.x: Vector = np.zeros(7)
        self.x[:4] = _to_z(detection.bbox)
        self.p = _P0.copy()
        self.class_name = detection.class_name
        self.confidence = detection.confidence
        self.hits = 1
        self.time_since_update = 0

    def predict(self) -> BBox:
        if self.x[2] + self.x[6] <= 0:  # area must stay positive
            self.x[6] = 0.0
        self.x = _F @ self.x
        self.p = _F @ self.p @ _F.T + _Q
        self.time_since_update += 1
        return _to_bbox(self.x)

    def update(self, detection: Detection) -> None:
        z = _to_z(detection.bbox)
        y = z - _H @ self.x
        s = _H @ self.p @ _H.T + _R
        k = self.p @ _H.T @ np.linalg.inv(s)
        self.x = self.x + k @ y
        self.p = (np.eye(7) - k @ _H) @ self.p
        self.confidence = detection.confidence
        self.hits += 1
        self.time_since_update = 0


class SortTracker:
    """Strategy: SORT tracking, matching the ``Tracker`` protocol."""

    def __init__(self, config: SortConfig) -> None:
        self._config = config
        self._tracks: list[_KalmanTrack] = []
        self._next_id = 1

    def update(self, detections: Sequence[Detection], frame: Frame) -> list[Track]:
        """Predict every track, match detections, and return confirmed matched tracks."""
        predictions = [track.predict() for track in self._tracks]
        matches, unmatched = self._associate(predictions, detections)

        for track_index, detection_index in matches:
            self._tracks[track_index].update(detections[detection_index])
        for detection_index in unmatched:
            self._tracks.append(_KalmanTrack(self._next_id, detections[detection_index]))
            self._next_id += 1
        self._tracks = [t for t in self._tracks if t.time_since_update <= self._config.max_age]

        height, width = frame.shape[:2]
        return [
            Track(t.track_id, _to_bbox(t.x).clip(width, height), t.class_name, t.confidence)
            for t in self._tracks
            if t.time_since_update == 0 and t.hits >= self._config.min_hits
        ]

    def _associate(
        self, predictions: Sequence[BBox], detections: Sequence[Detection]
    ) -> tuple[list[tuple[int, int]], list[int]]:
        if not predictions or not detections:
            return [], list(range(len(detections)))
        iou = iou_matrix(predictions, [d.bbox for d in detections])
        for i, track in enumerate(self._tracks):  # class-aware: never swap a person for a car
            for j, detection in enumerate(detections):
                if track.class_name != detection.class_name:
                    iou[i, j] = 0.0
        rows, cols = linear_sum_assignment(-iou)
        matches = [
            (int(r), int(c))
            for r, c in zip(rows, cols, strict=True)
            if iou[r, c] >= self._config.iou_threshold
        ]
        matched = {c for _, c in matches}
        return matches, [j for j in range(len(detections)) if j not in matched]

    def reset(self) -> None:
        """Forget all tracks; IDs restart from 1."""
        self._tracks = []
        self._next_id = 1

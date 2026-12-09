"""Deep SORT tracker (deep-sort-realtime).

Strategy (implements ``Tracker``) + Adapter (converts deep-sort-realtime
tracks into our ``Track`` dataclasses). Motion (Kalman filter + IoU) and
appearance (embeddings) together keep IDs stable through short occlusions.
"""

from collections.abc import Iterable, Sequence
from typing import Any

from tracker.config import DeepSortConfig
from tracker.core.domain import BBox, Detection, Frame, Track
from tracker.core.trackers.embedder import Embedder


def tracks_from_deepsort(raw_tracks: Iterable[Any], width: int, height: int) -> list[Track]:
    """Adapt deep-sort-realtime tracks to ``list[Track]``.

    Only confirmed tracks matched to a detection *this* frame are returned:
    predicted-only boxes would drift and look like ghosts. Identity is still
    kept for ``max_age`` frames, so an object that reappears keeps its ID.
    """
    tracks: list[Track] = []
    for raw in raw_tracks:
        if not raw.is_confirmed() or raw.time_since_update > 0:
            continue
        ltrb = raw.to_ltrb(orig=True)
        if ltrb is None:
            continue
        x1, y1, x2, y2 = (float(v) for v in ltrb)
        bbox = BBox(min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)).clip(width, height)
        confidence = raw.get_det_conf()
        tracks.append(
            Track(
                track_id=int(raw.track_id),
                bbox=bbox,
                class_name=str(raw.get_det_class()),
                confidence=min(max(float(confidence), 0.0), 1.0) if confidence is not None else 0.0,
            )
        )
    return tracks


class DeepSortTracker:
    """Assigns persistent IDs using motion and appearance."""

    def __init__(self, config: DeepSortConfig, embedder: Embedder) -> None:
        self._config = config
        self._embedder = embedder
        self._tracker = self._create()

    def _create(self) -> Any:
        from deep_sort_realtime.deepsort_tracker import DeepSort  # noqa: PLC0415 - heavy

        return DeepSort(
            max_age=self._config.max_age,
            n_init=self._config.n_init,
            max_iou_distance=self._config.max_iou_distance,
            max_cosine_distance=self._config.max_cosine_distance,
            nn_budget=self._config.nn_budget,
            embedder=None,  # we supply embeddings ourselves (see embedder.py)
            bgr=True,
        )

    def update(self, detections: Sequence[Detection], frame: Frame) -> list[Track]:
        """Advance the tracker by one frame."""
        raw_detections = [(list(d.bbox.to_xywh()), d.confidence, d.class_name) for d in detections]
        embeddings = self._embedder.embed(frame, [d.bbox for d in detections])
        raw_tracks = self._tracker.update_tracks(raw_detections, embeds=embeddings)
        height, width = frame.shape[:2]
        return tracks_from_deepsort(raw_tracks, width, height)

    def reset(self) -> None:
        """Forget all tracks; IDs restart from 1."""
        self._tracker = self._create()

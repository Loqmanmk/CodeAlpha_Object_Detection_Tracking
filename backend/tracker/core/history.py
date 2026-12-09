"""Short per-track position history, used to draw motion trails.

Kept outside the renderer so that drawing stays a pure function of its
inputs, and outside the tracker so any tracking strategy gets trails for free.
"""

from collections import deque
from collections.abc import Mapping, Sequence

from tracker.core.domain import Point, Track


class TrackHistory:
    """Remembers the last ``max_points`` anchor points of each track.

    The anchor is the bottom-centre of the box, the same point the line and
    zone analytics use, so a trail shows exactly why a crossing was counted.
    Tracks unseen for ``forget_after`` updates are dropped to bound memory.
    """

    def __init__(self, max_points: int, forget_after: int) -> None:
        self._max_points = max(0, max_points)
        self._forget_after = max(1, forget_after)
        self._points: dict[int, deque[Point]] = {}
        self._last_seen: dict[int, int] = {}
        self._tick = 0

    def update(self, tracks: Sequence[Track]) -> None:
        """Record this frame's positions and forget stale tracks."""
        self._tick += 1
        if self._max_points == 0:
            return
        for track in tracks:
            points = self._points.setdefault(track.track_id, deque(maxlen=self._max_points))
            points.append(track.bbox.bottom_center)
            self._last_seen[track.track_id] = self._tick
        stale = [
            tid for tid, seen in self._last_seen.items() if self._tick - seen > self._forget_after
        ]
        for track_id in stale:
            del self._points[track_id]
            del self._last_seen[track_id]

    def trails(self) -> Mapping[int, Sequence[Point]]:
        """Snapshot of every remembered trail, oldest point first."""
        return {track_id: tuple(points) for track_id, points in self._points.items()}

    def clear(self) -> None:
        """Forget everything (e.g. after a tracker reset)."""
        self._points.clear()
        self._last_seen.clear()

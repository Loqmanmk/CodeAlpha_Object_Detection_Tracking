"""Line-crossing counter: IN/OUT totals per class.

Counting rules (each one is covered by a unit test):

* An object is located by the bottom-centre of its box (where it touches
  the ground), in normalised coordinates so the line works at any resolution.
* A crossing happens when the object moves from one side of the line to the
  other **and** its path passes through the drawn segment. Passing beyond the
  line's ends does not count.
* Touching the line and going back is not a crossing: we compare against the
  last position that was strictly on one side.
* Direction: walking along the line from ``start`` to ``end``, moving from the
  left-hand side to the right-hand side is ``in``; the reverse is ``out``.
* Each track ID is counted at most once per direction, so a person lingering
  on the line (box jitter) cannot inflate the totals.
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from tracker.config import LineCounterConfig
from tracker.core.analyzers.geometry import normalize, segments_intersect, side_of_line
from tracker.core.domain import Direction, FrameInfo, LineCrossed, LineOverlay, Point, Track
from tracker.core.interfaces import EventPublisher
from tracker.logging_setup import get_logger

logger = get_logger(__name__)


@dataclass(slots=True)
class _TrackState:
    anchor: Point
    side: int
    last_seen: int
    counted: set[Direction] = field(default_factory=set)


class LineCounter:
    """Counts tracks crossing one line and publishes a ``LineCrossed`` event per crossing."""

    def __init__(
        self,
        config: LineCounterConfig,
        publisher: EventPublisher,
        *,
        forget_after: int = 30,
    ) -> None:
        self._line_id = config.id
        self._start = Point(*config.start)
        self._end = Point(*config.end)
        self._publisher = publisher
        self._forget_after = max(1, forget_after)
        self._states: dict[int, _TrackState] = {}
        self._in: Counter[str] = Counter()
        self._out: Counter[str] = Counter()
        self._tick = 0

    @property
    def name(self) -> str:
        """Identifier used to prefix stats keys."""
        return "line_counter"

    def process(self, tracks: Sequence[Track], frame: FrameInfo) -> None:
        """Detect crossings for the tracks visible in this frame."""
        self._tick += 1
        for track in tracks:
            anchor = normalize(track.bbox.bottom_center, frame.width, frame.height)
            side = side_of_line(anchor, self._start, self._end)
            state = self._states.get(track.track_id)
            if state is None:
                if side != 0:
                    self._states[track.track_id] = _TrackState(anchor, side, self._tick)
                continue
            state.last_seen = self._tick
            if side == 0:
                continue  # on the line: wait until it is clearly on one side
            if side != state.side and segments_intersect(
                state.anchor, anchor, self._start, self._end
            ):
                self._register(track, "in" if side > 0 else "out", state, frame.timestamp)
            state.anchor, state.side = anchor, side
        self._forget_stale()

    def _register(
        self, track: Track, direction: Direction, state: _TrackState, timestamp: float
    ) -> None:
        if direction in state.counted:
            return
        state.counted.add(direction)
        (self._in if direction == "in" else self._out)[track.class_name] += 1
        self._publisher.publish(
            LineCrossed(
                track_id=track.track_id,
                class_name=track.class_name,
                direction=direction,
                timestamp=timestamp,
                line_id=self._line_id,
            )
        )
        logger.info(
            "line_crossed",
            line_id=self._line_id,
            track_id=track.track_id,
            class_name=track.class_name,
            direction=direction,
        )

    def _forget_stale(self) -> None:
        stale = [
            tid for tid, s in self._states.items() if self._tick - s.last_seen > self._forget_after
        ]
        for track_id in stale:
            del self._states[track_id]

    def stats(self) -> Mapping[str, int | float]:
        """Totals and per-class counts, e.g. ``{"in": 3, "out": 1, "in.person": 2, ...}``."""
        result: dict[str, int | float] = {
            "in": self._in.total(),
            "out": self._out.total(),
        }
        result.update({f"in.{cls}": n for cls, n in sorted(self._in.items())})
        result.update({f"out.{cls}": n for cls, n in sorted(self._out.items())})
        return result

    def line_overlay(self) -> LineOverlay:
        """Geometry and totals for the renderer."""
        return LineOverlay(
            line_id=self._line_id,
            start=self._start,
            end=self._end,
            in_count=self._in.total(),
            out_count=self._out.total(),
        )

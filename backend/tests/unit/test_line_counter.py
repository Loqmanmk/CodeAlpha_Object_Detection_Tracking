"""Line-crossing rules. Default line: horizontal at y=0.6, walking left to right.

With that line, moving DOWN the image counts as "in" and moving UP as "out".
"""

from collections.abc import Sequence

import pytest

from tracker.config import LineCounterConfig
from tracker.core.analyzers import LineCounter
from tracker.core.domain import BBox, Event, FrameInfo, LineCrossed, Point, Track
from tracker.core.interfaces import Analyzer, LineOverlayProvider

SIZE = 100  # frame is SIZE x SIZE pixels


class Recorder:
    def __init__(self) -> None:
        self.events: list[Event] = []

    def publish(self, event: Event) -> None:
        self.events.append(event)


def track_at(track_id: int, x: float, y: float, class_name: str = "person") -> Track:
    """A track whose bottom-centre (the counting anchor) is at normalised (x, y)."""
    px, py = x * SIZE, y * SIZE
    return Track(track_id, BBox(px - 5, py - 20, px + 5, py), class_name, 0.9)


def run(
    counter: LineCounter,
    path: Sequence[tuple[float, float]],
    track_id: int = 1,
    class_name: str = "person",
    size: int = SIZE,
) -> None:
    for i, (x, y) in enumerate(path):
        px, py = x * size, y * size
        track = Track(track_id, BBox(px - 5, py - 20, px + 5, py), class_name, 0.9)
        counter.process([track], FrameInfo(i, i / 10, size, size))


@pytest.fixture
def recorder() -> Recorder:
    return Recorder()


@pytest.fixture
def counter(recorder: Recorder) -> LineCounter:
    return LineCounter(LineCounterConfig(id="gate"), recorder)


def test_satisfies_protocols(counter: LineCounter) -> None:
    assert isinstance(counter, Analyzer)
    assert isinstance(counter, LineOverlayProvider)


def test_moving_down_counts_in_and_publishes_an_event(
    counter: LineCounter, recorder: Recorder
) -> None:
    run(counter, [(0.5, 0.4), (0.5, 0.55), (0.5, 0.7)])

    assert counter.stats()["in"] == 1
    assert counter.stats()["out"] == 0
    assert recorder.events == [
        LineCrossed(track_id=1, class_name="person", direction="in", timestamp=0.2, line_id="gate")
    ]


def test_moving_up_counts_out(counter: LineCounter) -> None:
    run(counter, [(0.5, 0.8), (0.5, 0.4)])

    assert (counter.stats()["in"], counter.stats()["out"]) == (0, 1)


def test_touching_the_line_without_crossing_does_not_count(
    counter: LineCounter, recorder: Recorder
) -> None:
    run(counter, [(0.5, 0.5), (0.5, 0.6), (0.5, 0.6), (0.5, 0.5)])

    assert counter.stats()["in"] == counter.stats()["out"] == 0
    assert recorder.events == []


def test_stopping_on_the_line_then_crossing_counts_once(counter: LineCounter) -> None:
    run(counter, [(0.5, 0.5), (0.5, 0.6), (0.5, 0.7)])

    assert counter.stats()["in"] == 1


def test_each_id_is_counted_once_per_direction(counter: LineCounter) -> None:
    # Jitter back and forth across the line many times.
    run(counter, [(0.5, 0.55), (0.5, 0.65)] * 5)

    assert (counter.stats()["in"], counter.stats()["out"]) == (1, 1)


def test_passing_beyond_the_end_of_the_line_does_not_count(recorder: Recorder) -> None:
    short = LineCounter(LineCounterConfig(start=(0.3, 0.6), end=(0.7, 0.6)), recorder)

    run(short, [(0.9, 0.4), (0.9, 0.8)])

    assert short.stats()["in"] == 0


def test_diagonal_path_through_the_segment_counts(recorder: Recorder) -> None:
    short = LineCounter(LineCounterConfig(start=(0.3, 0.6), end=(0.7, 0.6)), recorder)

    run(short, [(0.2, 0.4), (0.8, 0.8)])

    assert short.stats()["in"] == 1


def test_counts_per_class_and_per_track(counter: LineCounter) -> None:
    run(counter, [(0.2, 0.5), (0.2, 0.7)], track_id=1, class_name="person")
    run(counter, [(0.4, 0.5), (0.4, 0.7)], track_id=2, class_name="car")
    run(counter, [(0.6, 0.7), (0.6, 0.5)], track_id=3, class_name="car")

    assert counter.stats() == {"in": 2, "out": 1, "in.car": 1, "in.person": 1, "out.car": 1}


def test_tracks_in_the_same_frame_are_independent(counter: LineCounter) -> None:
    counter.process([track_at(1, 0.2, 0.5), track_at(2, 0.8, 0.7)], FrameInfo(0, 0, SIZE, SIZE))
    counter.process([track_at(1, 0.2, 0.7), track_at(2, 0.8, 0.5)], FrameInfo(1, 0.1, SIZE, SIZE))

    assert (counter.stats()["in"], counter.stats()["out"]) == (1, 1)


def test_works_the_same_at_any_resolution(recorder: Recorder) -> None:
    small = LineCounter(LineCounterConfig(), recorder)
    large = LineCounter(LineCounterConfig(), recorder)

    run(small, [(0.5, 0.5), (0.5, 0.7)], size=64)
    run(large, [(0.5, 0.5), (0.5, 0.7)], size=1920)

    assert small.stats() == large.stats()


def test_forgotten_track_is_not_counted_on_reappearance(recorder: Recorder) -> None:
    counter = LineCounter(LineCounterConfig(), recorder, forget_after=2)
    counter.process([track_at(1, 0.5, 0.5)], FrameInfo(0, 0, SIZE, SIZE))
    for i in range(1, 4):  # unseen for 3 frames > forget_after
        counter.process([], FrameInfo(i, i / 10, SIZE, SIZE))
    counter.process([track_at(1, 0.5, 0.7)], FrameInfo(4, 0.4, SIZE, SIZE))

    assert counter.stats()["in"] == 0


def test_line_overlay_reports_geometry_and_totals(counter: LineCounter) -> None:
    run(counter, [(0.5, 0.5), (0.5, 0.7)])

    overlay = counter.line_overlay()

    assert overlay.line_id == "gate"
    assert (overlay.start, overlay.end) == (Point(0.0, 0.6), Point(1.0, 0.6))
    assert (overlay.in_count, overlay.out_count) == (1, 0)

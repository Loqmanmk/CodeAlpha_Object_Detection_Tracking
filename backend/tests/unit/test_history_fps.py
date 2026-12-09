import pytest

from tracker.core.domain import BBox, Point, Track
from tracker.core.fps import FpsMeter
from tracker.core.history import TrackHistory


def _track(track_id: int, x: float) -> Track:
    return Track(track_id, BBox(x, 0, x + 10, 20), "person", 0.9)


class TestTrackHistory:
    def test_records_bottom_center_points_in_order(self) -> None:
        history = TrackHistory(max_points=5, forget_after=10)
        for x in (0, 10, 20):
            history.update([_track(1, x)])

        assert history.trails()[1] == (Point(5, 20), Point(15, 20), Point(25, 20))

    def test_keeps_only_the_latest_points(self) -> None:
        history = TrackHistory(max_points=2, forget_after=10)
        for x in (0, 10, 20):
            history.update([_track(1, x)])

        assert [p.x for p in history.trails()[1]] == [15, 25]

    def test_forgets_tracks_not_seen_for_a_while(self) -> None:
        history = TrackHistory(max_points=5, forget_after=2)
        history.update([_track(1, 0), _track(2, 0)])
        for _ in range(3):
            history.update([_track(2, 0)])

        assert set(history.trails()) == {2}

    def test_zero_length_disables_trails(self) -> None:
        history = TrackHistory(max_points=0, forget_after=5)
        history.update([_track(1, 0)])

        assert history.trails() == {}

    def test_clear(self) -> None:
        history = TrackHistory(max_points=5, forget_after=5)
        history.update([_track(1, 0)])
        history.clear()

        assert history.trails() == {}


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


class TestFpsMeter:
    def test_zero_until_two_frames(self) -> None:
        meter = FpsMeter(window=5, clock=FakeClock())

        assert meter.fps == 0.0
        assert meter.tick() == 0.0

    def test_steady_rate(self) -> None:
        clock = FakeClock()
        meter = FpsMeter(window=5, clock=clock)
        for _ in range(10):
            meter.tick()
            clock.now += 0.1

        assert meter.fps == pytest.approx(10.0)

    def test_moving_window_follows_a_slowdown(self) -> None:
        clock = FakeClock()
        meter = FpsMeter(window=3, clock=clock)
        for step in (0.1, 0.1, 0.1, 0.5, 0.5, 0.5, 0.5):
            meter.tick()
            clock.now += step
        meter.tick()

        assert meter.fps == pytest.approx(2.0)

    def test_reset(self) -> None:
        clock = FakeClock()
        meter = FpsMeter(clock=clock)
        meter.tick()
        clock.now = 1
        meter.tick()
        meter.reset()

        assert meter.fps == 0.0

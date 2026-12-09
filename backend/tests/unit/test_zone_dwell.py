"""Zone dwell rules. Zone: the square x 0.2-0.6, y 0.2-0.6 of a 100x100 frame."""

import pytest

from tests.fakes import blank_frame
from tracker.config import RenderingConfig, ZoneConfig, ZoneDwellConfig
from tracker.core.analyzers import ZoneDwell
from tracker.core.analyzers.geometry import point_in_polygon
from tracker.core.domain import BBox, Event, FrameInfo, Point, Track, ZoneEntered, ZoneExited
from tracker.core.interfaces import Analyzer, RenderContext, ZoneOverlayProvider
from tracker.core.rendering import OpenCvRenderer, color_for_id

SIZE = 100
SQUARE = [Point(0.2, 0.2), Point(0.6, 0.2), Point(0.6, 0.6), Point(0.2, 0.6)]


class Recorder:
    def __init__(self) -> None:
        self.events: list[Event] = []

    def publish(self, event: Event) -> None:
        self.events.append(event)


def track(track_id: int, x: float, y: float, cls: str = "person") -> Track:
    """A track whose bottom-centre (the anchor) is at normalised (x, y)."""
    px, py = x * SIZE, y * SIZE
    return Track(track_id, BBox(px - 5, py - 10, px + 5, py), cls, 0.9)


def frame(i: int, t: float) -> FrameInfo:
    return FrameInfo(index=i, timestamp=t, width=SIZE, height=SIZE)


@pytest.fixture
def recorder() -> Recorder:
    return Recorder()


@pytest.fixture
def zone(recorder: Recorder) -> ZoneDwell:
    config = ZoneDwellConfig(
        enabled=True,
        zones=[ZoneConfig(id="square", polygon=[(p.x, p.y) for p in SQUARE])],
    )
    return ZoneDwell(config, recorder, forget_after=2)


def run(zone: ZoneDwell, path: list[tuple[float, float] | None], track_id: int = 1) -> None:
    """Feed one position per second; ``None`` means the track is not visible."""
    for i, position in enumerate(path):
        tracks = [] if position is None else [track(track_id, *position)]
        zone.process(tracks, frame(i, float(i)))


class TestPointInPolygon:
    @pytest.mark.parametrize(
        ("point", "inside"),
        [
            (Point(0.4, 0.4), True),
            (Point(0.1, 0.4), False),
            (Point(0.7, 0.7), False),
            (Point(0.2, 0.4), True),  # on an edge
            (Point(0.6, 0.6), True),  # on a corner
        ],
    )
    def test_square(self, point: Point, inside: bool) -> None:
        assert point_in_polygon(point, SQUARE) is inside

    def test_concave_polygon(self) -> None:
        # A "U" shape: the notch at the top middle is outside.
        u_shape = [
            Point(0, 0), Point(0.3, 0), Point(0.3, 0.6), Point(0.6, 0.6),
            Point(0.6, 0), Point(0.9, 0), Point(0.9, 1), Point(0, 1),
        ]  # fmt: skip

        assert point_in_polygon(Point(0.45, 0.3), u_shape) is False
        assert point_in_polygon(Point(0.45, 0.8), u_shape) is True
        assert point_in_polygon(Point(0.1, 0.3), u_shape) is True

    def test_degenerate_polygon(self) -> None:
        assert point_in_polygon(Point(0, 0), SQUARE[:2]) is False


def test_satisfies_protocols(zone: ZoneDwell) -> None:
    assert isinstance(zone, Analyzer)
    assert isinstance(zone, ZoneOverlayProvider)


def test_enter_then_exit_measures_dwell(zone: ZoneDwell, recorder: Recorder) -> None:
    run(zone, [(0.1, 0.4), (0.3, 0.4), (0.4, 0.4), (0.5, 0.4), (0.8, 0.4)])

    assert recorder.events == [
        ZoneEntered(track_id=1, class_name="person", zone_id="square", timestamp=1.0),
        ZoneExited(1, "person", "square", timestamp=4.0, dwell_seconds=3.0),
    ]
    stats = zone.stats()
    assert stats["square.visits"] == 1
    assert stats["square.inside"] == 0
    assert stats["square.avg_dwell_s"] == pytest.approx(3.0)
    assert stats["square.max_dwell_s"] == pytest.approx(3.0)


def test_staying_on_the_border_is_not_leaving(zone: ZoneDwell, recorder: Recorder) -> None:
    run(zone, [(0.4, 0.4), (0.2, 0.4), (0.2, 0.4), (0.4, 0.4)])

    assert [type(e).__name__ for e in recorder.events] == ["ZoneEntered"]


def test_a_track_that_disappears_is_closed_when_last_seen(
    zone: ZoneDwell, recorder: Recorder
) -> None:
    run(zone, [(0.4, 0.4), (0.4, 0.4), None, None, None, None])

    exited = [e for e in recorder.events if isinstance(e, ZoneExited)]
    assert len(exited) == 1
    assert exited[0].timestamp == 1.0
    assert exited[0].dwell_seconds == pytest.approx(1.0)


def test_average_and_longest_over_several_visits(zone: ZoneDwell) -> None:
    run(zone, [(0.4, 0.4), (0.4, 0.4), (0.8, 0.8)], track_id=1)  # 2 s
    zone.process([track(2, 0.4, 0.4)], frame(10, 10.0))
    zone.process([track(2, 0.4, 0.4)], frame(11, 14.0))
    zone.process([track(2, 0.9, 0.9)], frame(12, 16.0))  # 6 s

    stats = zone.stats()
    assert stats["square.visits"] == 2
    assert stats["square.avg_dwell_s"] == pytest.approx(4.0)
    assert stats["square.max_dwell_s"] == pytest.approx(6.0)


def test_overlay_reports_live_dwell_per_track(zone: ZoneDwell) -> None:
    run(zone, [(0.4, 0.4), (0.4, 0.4), (0.4, 0.4)])

    (overlay,) = zone.zone_overlays()

    assert overlay.zone_id == "square"
    assert overlay.inside == 1
    assert overlay.dwell_by_track == {1: pytest.approx(2.0)}


def test_renderer_draws_the_zone_and_dwell_label() -> None:
    config = RenderingConfig(show_fps=False)
    zone = ZoneDwell(
        ZoneDwellConfig(
            enabled=True,
            zones=[ZoneConfig(id="dock", polygon=[(0.1, 0.1), (0.9, 0.1), (0.9, 0.9), (0.1, 0.9)])],
        ),
        Recorder(),
    )
    image = blank_frame(200, 200)
    inside = Track(4, BBox(80, 80, 120, 140), "person", 0.9)
    zone.process([inside], FrameInfo(0, 0.0, 200, 200))
    zone.process([inside], FrameInfo(1, 5.0, 200, 200))
    renderer = OpenCvRenderer(config)

    with_zone = renderer.render(image, [inside], RenderContext(zones=zone.zone_overlays()))
    without = renderer.render(image, [inside], RenderContext())

    assert tuple(int(c) for c in with_zone[100, 20]) == config.zone_color  # outline
    assert with_zone[100, 50].any(), "zone interior is tinted"
    assert not without[100, 50].any()
    # The track's label grows by the dwell time, so it covers more pixels.
    colour = color_for_id(4, config.palette_seed)
    label_pixels = (with_zone[40:80] == colour).all(axis=-1).sum()
    plain_pixels = (without[40:80] == colour).all(axis=-1).sum()
    assert label_pixels > plain_pixels

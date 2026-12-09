import numpy as np

from tests.fakes import blank_frame
from tracker.config import RenderingConfig
from tracker.core.domain import BBox, Detection, LineOverlay, Point, Track
from tracker.core.interfaces import RenderContext, Renderer
from tracker.core.rendering import OpenCvRenderer, color_for_id, readable_text_color


class TestColors:
    def test_same_id_same_color(self) -> None:
        assert color_for_id(7, seed=3) == color_for_id(7, seed=3)

    def test_neighbouring_ids_get_distinct_colors(self) -> None:
        colors = {color_for_id(i) for i in range(20)}

        assert len(colors) == 20

    def test_colors_are_valid_bgr(self) -> None:
        for i in range(50):
            assert all(0 <= channel <= 255 for channel in color_for_id(i))

    def test_text_color_contrasts_with_background(self) -> None:
        assert readable_text_color((255, 255, 255)) == (0, 0, 0)
        assert readable_text_color((0, 0, 0)) == (255, 255, 255)
        assert readable_text_color((0, 255, 255)) == (0, 0, 0)  # yellow -> black text


class TestRenderer:
    def test_is_a_renderer(self) -> None:
        assert isinstance(OpenCvRenderer(RenderingConfig()), Renderer)

    def test_draws_tracks_without_touching_input(self) -> None:
        frame = blank_frame(200, 150)
        track = Track(3, BBox(40, 50, 120, 130), "person", 0.8)

        out = OpenCvRenderer(RenderingConfig()).render(frame, [track], RenderContext())

        assert not frame.any(), "input frame must stay untouched"
        assert out.shape == frame.shape
        # Box edge is drawn in the track's colour.
        assert tuple(int(c) for c in out[90, 40]) == color_for_id(3, RenderingConfig().palette_seed)

    def test_draws_raw_detections_in_detection_only_mode(self) -> None:
        frame = blank_frame(200, 150)
        detection = Detection(BBox(40, 50, 120, 130), 0.7, 2, "car")

        out = OpenCvRenderer(RenderingConfig()).render(
            frame, [], RenderContext(detections=[detection])
        )

        assert out[90, 40].any()

    def test_boxes_outside_the_frame_are_clipped_not_crashing(self) -> None:
        frame = blank_frame(100, 80)
        track = Track(1, BBox(-50, -50, 500, 500), "car", 0.5)

        out = OpenCvRenderer(RenderingConfig()).render(frame, [track], RenderContext())

        assert out.shape == frame.shape

    def test_label_stays_inside_the_frame_at_the_right_edge(self) -> None:
        frame = blank_frame(200, 150)
        track = Track(1, BBox(185, 60, 199, 120), "person", 0.8)
        config = RenderingConfig(show_fps=False)

        out = OpenCvRenderer(config).render(frame, [track], RenderContext())

        # The label background extends left of the box instead of being cut off.
        color = np.array(color_for_id(1, config.palette_seed), dtype=np.uint8)
        left_of_box = out[30:60, :150]
        assert (left_of_box == color).all(axis=-1).any()

    def test_label_without_confidence(self) -> None:
        frame = blank_frame(200, 150)
        track = Track(1, BBox(40, 50, 120, 130), "person", 0.8)
        with_conf = OpenCvRenderer(RenderingConfig()).render(frame, [track], RenderContext())
        without_conf = OpenCvRenderer(RenderingConfig(show_confidence=False)).render(
            frame, [track], RenderContext()
        )

        assert not np.array_equal(with_conf, without_conf)

    def test_draws_trail_in_track_color(self) -> None:
        frame = blank_frame(300, 200)
        track = Track(5, BBox(200, 100, 240, 180), "person", 0.9)
        trail = [Point(20, 150), Point(80, 150), Point(140, 150)]
        config = RenderingConfig(show_fps=False)

        out = OpenCvRenderer(config).render(frame, [track], RenderContext(trails={5: trail}))

        assert tuple(int(c) for c in out[150, 110]) == color_for_id(5, config.palette_seed)

    def test_trails_of_tracks_not_in_frame_are_not_drawn(self) -> None:
        frame = blank_frame(300, 200)
        trail = [Point(20, 150), Point(140, 150)]

        out = OpenCvRenderer(RenderingConfig(show_fps=False)).render(
            frame, [], RenderContext(trails={9: trail})
        )

        assert not out.any()

    def test_fps_badge_is_drawn_only_when_enabled(self) -> None:
        frame = blank_frame(300, 200, value=200)

        shown = OpenCvRenderer(RenderingConfig()).render(frame, [], RenderContext(fps=12.3))
        hidden = OpenCvRenderer(RenderingConfig(show_fps=False)).render(
            frame, [], RenderContext(fps=12.3)
        )

        assert shown[12, 12].mean() < 200, "badge darkens the corner"
        assert np.array_equal(hidden, frame)


def test_counting_line_arrow_and_count_badge_are_drawn() -> None:
    frame = blank_frame(200, 100)
    config = RenderingConfig(show_fps=False)
    line = LineOverlay("main", Point(0.0, 0.5), Point(1.0, 0.5), in_count=3, out_count=1)

    out = OpenCvRenderer(config).render(frame, [], RenderContext(lines=[line]))

    assert tuple(int(c) for c in out[50, 150]) == config.line_color  # the line itself
    assert out[60:75, 100].any(), "arrow points down, to the 'in' side"
    assert out[12, 12].any(), "IN/OUT badge in the corner"

import numpy as np

from tests.fakes import blank_frame
from tracker.config import RenderingConfig
from tracker.core.domain import BBox, Detection, Track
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

    def test_label_without_confidence(self) -> None:
        frame = blank_frame(200, 150)
        track = Track(1, BBox(40, 50, 120, 130), "person", 0.8)
        with_conf = OpenCvRenderer(RenderingConfig()).render(frame, [track], RenderContext())
        without_conf = OpenCvRenderer(RenderingConfig(show_confidence=False)).render(
            frame, [track], RenderContext()
        )

        assert not np.array_equal(with_conf, without_conf)

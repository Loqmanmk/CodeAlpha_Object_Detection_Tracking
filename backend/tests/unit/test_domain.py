import dataclasses
import math

import numpy as np
import pytest

from tracker.core.domain import (
    BBox,
    Detection,
    LineCrossed,
    Point,
    Track,
    VideoFrame,
    ZoneExited,
)


class TestBBox:
    def test_geometry_helpers(self) -> None:
        box = BBox(10, 20, 50, 100)

        assert box.width == 40
        assert box.height == 80
        assert box.area == 3200
        assert box.center == Point(30, 60)
        assert box.bottom_center == Point(30, 100)
        assert box.to_xywh() == (10, 20, 40, 80)

    def test_from_xywh_round_trips(self) -> None:
        box = BBox.from_xywh(5, 6, 10, 20)

        assert box == BBox(5, 6, 15, 26)
        assert box.to_xywh() == (5, 6, 10, 20)

    def test_to_int_xyxy_rounds(self) -> None:
        assert BBox(1.4, 1.6, 9.5, 10.49).to_int_xyxy() == (1, 2, 10, 10)

    @pytest.mark.parametrize(
        "coords",
        [(10, 0, 5, 10), (0, 10, 10, 5), (math.nan, 0, 1, 1), (0, 0, math.inf, 1)],
    )
    def test_rejects_invalid_coordinates(self, coords: tuple[float, ...]) -> None:
        with pytest.raises(ValueError, match="BBox"):
            BBox(*coords)

    def test_zero_size_box_is_allowed(self) -> None:
        assert BBox(3, 3, 3, 3).area == 0

    def test_clip_to_frame(self) -> None:
        assert BBox(-10, -5, 700, 500).clip(640, 480) == BBox(0, 0, 640, 480)

    def test_iou(self) -> None:
        a = BBox(0, 0, 10, 10)

        assert a.iou(a) == 1.0
        assert a.iou(BBox(20, 20, 30, 30)) == 0.0
        assert a.iou(BBox(5, 0, 15, 10)) == pytest.approx(50 / 150)
        assert BBox(0, 0, 0, 0).iou(BBox(0, 0, 0, 0)) == 0.0

    def test_is_immutable(self) -> None:
        box = BBox(0, 0, 1, 1)

        with pytest.raises(dataclasses.FrozenInstanceError):
            box.x1 = 5  # type: ignore[misc]


@pytest.mark.parametrize("confidence", [-0.01, 1.01])
def test_detection_rejects_out_of_range_confidence(confidence: float) -> None:
    with pytest.raises(ValueError, match="confidence"):
        Detection(BBox(0, 0, 1, 1), confidence, 0, "person")


@pytest.mark.parametrize("confidence", [-0.5, 2.0])
def test_track_rejects_out_of_range_confidence(confidence: float) -> None:
    with pytest.raises(ValueError, match="confidence"):
        Track(1, BBox(0, 0, 1, 1), "person", confidence)


def test_video_frame_exposes_size() -> None:
    frame = VideoFrame(index=0, timestamp=0.0, image=np.zeros((480, 640, 3), dtype=np.uint8))

    assert (frame.width, frame.height) == (640, 480)


def test_events_are_value_objects() -> None:
    a = LineCrossed(track_id=1, class_name="car", direction="in", timestamp=1.0)
    b = LineCrossed(track_id=1, class_name="car", direction="in", timestamp=1.0)

    assert a == b
    assert a.line_id == "default"
    assert hash(a) == hash(b)

    exited = ZoneExited(1, "person", "entrance", timestamp=5.0, dwell_seconds=2.5)
    assert exited.dwell_seconds == 2.5

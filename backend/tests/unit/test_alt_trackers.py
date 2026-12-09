"""SORT (own implementation) and ByteTrack (ultralytics adapter)."""

import numpy as np
import pytest

from tests.fakes import blank_frame
from tracker.config import ByteTrackConfig, SortConfig, TrackerConfig
from tracker.core.domain import BBox, Detection
from tracker.core.interfaces import Tracker
from tracker.core.trackers import (
    ByteTrackTracker,
    DetectionBatch,
    SortTracker,
    TrackerFactory,
    tracks_from_rows,
)
from tracker.core.trackers.sort import iou_matrix

FRAME = blank_frame(320, 240)


def det(x: float, y: float = 60, cls: str = "person", conf: float = 0.9) -> Detection:
    class_id = {"person": 0, "car": 2}[cls]
    return Detection(BBox(x, y, x + 30, y + 60), conf, class_id, cls)


# --------------------------------------------------------------------- SORT


class TestSort:
    def test_is_a_tracker(self) -> None:
        assert isinstance(SortTracker(SortConfig()), Tracker)

    def test_confirms_after_min_hits_and_keeps_the_id(self) -> None:
        tracker = SortTracker(SortConfig(min_hits=3))

        per_frame = [tracker.update([det(10 + 5 * i)], FRAME) for i in range(8)]

        assert per_frame[0] == per_frame[1] == []  # not confirmed yet
        ids = {t.track_id for frame in per_frame[2:] for t in frame}
        assert ids == {1}

    def test_box_follows_the_object(self) -> None:
        tracker = SortTracker(SortConfig(min_hits=1))
        for i in range(6):
            tracks = tracker.update([det(10 + 10 * i)], FRAME)

        assert tracks[0].bbox.x1 == pytest.approx(60, abs=3)

    def test_two_objects_keep_separate_ids(self) -> None:
        tracker = SortTracker(SortConfig(min_hits=1))
        history = [
            {
                t.track_id: t.bbox.x1
                for t in tracker.update([det(20 + 4 * i), det(250 - 4 * i)], FRAME)
            }
            for i in range(6)
        ]

        assert all(set(frame) == {1, 2} for frame in history)
        assert history[-1][1] < history[-1][2]  # track 1 is still the left-hand object

    def test_never_gives_a_car_a_persons_id(self) -> None:
        tracker = SortTracker(SortConfig(min_hits=1))
        tracker.update([det(50, cls="person")], FRAME)

        tracks = tracker.update([det(50, cls="car")], FRAME)

        assert [t.track_id for t in tracks] == [2]

    def test_object_reappearing_within_max_age_keeps_id(self) -> None:
        tracker = SortTracker(SortConfig(min_hits=1, max_age=5))
        first = [tracker.update([det(50)], FRAME) for _ in range(3)][-1]
        tracker.update([], FRAME)

        again = tracker.update([det(52)], FRAME)

        assert again[0].track_id == first[0].track_id

    def test_forgets_after_max_age(self) -> None:
        tracker = SortTracker(SortConfig(min_hits=1, max_age=1))
        tracker.update([det(50)], FRAME)
        for _ in range(3):
            tracker.update([], FRAME)

        assert tracker.update([det(50)], FRAME)[0].track_id == 2

    def test_reset_restarts_ids(self) -> None:
        tracker = SortTracker(SortConfig(min_hits=1))
        tracker.update([det(50)], FRAME)
        tracker.reset()

        assert tracker.update([det(200)], FRAME)[0].track_id == 1

    def test_iou_matrix_shapes(self) -> None:
        assert iou_matrix([], [BBox(0, 0, 1, 1)]).shape == (0, 1)
        assert iou_matrix([BBox(0, 0, 2, 2)], [BBox(0, 0, 2, 2)])[0, 0] == pytest.approx(1)


# ---------------------------------------------------------------- ByteTrack


class TestByteTrackAdapter:
    def test_detection_batch_uses_centre_xywh_and_masks(self) -> None:
        batch = DetectionBatch.from_detections([det(10), det(100, conf=0.2)])

        np.testing.assert_allclose(batch.xywh[0], [25, 90, 30, 60])
        assert len(batch) == 2
        assert len(batch[batch.conf > 0.5]) == 1

    def test_rows_become_tracks_with_our_class_names(self) -> None:
        detections = [det(10), det(100, cls="car")]
        rows = np.array([[100, 60, 130, 120, 7, 0.8, 2, 1]], dtype=np.float32)

        (track,) = tracks_from_rows(rows, detections, 320, 240)

        assert track.track_id == 7
        assert track.class_name == "car"
        assert track.bbox == BBox(100, 60, 130, 120)
        assert track.confidence == pytest.approx(0.8)

    def test_empty_rows(self) -> None:
        assert tracks_from_rows(np.empty((0, 8)), [], 320, 240) == []


class TestByteTrack:
    def test_is_a_tracker(self) -> None:
        assert isinstance(ByteTrackTracker(ByteTrackConfig()), Tracker)

    def test_keeps_the_id_of_a_moving_object(self) -> None:
        tracker = ByteTrackTracker(ByteTrackConfig())

        ids = {t.track_id for i in range(8) for t in tracker.update([det(10 + 5 * i)], FRAME)}

        assert len(ids) == 1

    def test_reset(self) -> None:
        tracker = ByteTrackTracker(ByteTrackConfig())
        for i in range(3):
            tracker.update([det(10 + 5 * i)], FRAME)
        tracker.reset()

        assert tracker.update([], FRAME) == []


@pytest.mark.parametrize(
    ("name", "expected"), [("sort", SortTracker), ("bytetrack", ByteTrackTracker)]
)
def test_factory_builds_each_tracker(name: str, expected: type) -> None:
    tracker = TrackerFactory.create(TrackerConfig.model_validate({"name": name}), "cpu")

    assert isinstance(tracker, expected)


@pytest.mark.parametrize(("name", "age"), [("deepsort", 11), ("sort", 12), ("bytetrack", 13)])
def test_max_age_follows_the_selected_tracker(name: str, age: int) -> None:
    config = TrackerConfig.model_validate(
        {
            "name": name,
            "deepsort": {"max_age": 11},
            "sort": {"max_age": 12},
            "bytetrack": {"track_buffer": 13},
        }
    )

    assert config.max_age == age

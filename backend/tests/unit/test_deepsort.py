from dataclasses import dataclass, field

import numpy as np
import pytest

from tests.fakes import FakeEmbedder, blank_frame
from tracker.config import DeepSortConfig, TrackerConfig
from tracker.core.domain import BBox, Detection
from tracker.core.interfaces import Tracker
from tracker.core.trackers import (
    DeepSortTracker,
    MobileNetEmbedder,
    TrackerFactory,
    tracks_from_deepsort,
)
from tracker.core.trackers.embedder import crop, preprocess

# ------------------------------------------------------------------ adapter


@dataclass
class RawTrack:
    """Mimics a deep-sort-realtime Track."""

    track_id: str
    ltrb: list[float] | None = field(default_factory=lambda: [10.0, 20.0, 50.0, 80.0])
    confirmed: bool = True
    time_since_update: int = 0
    det_conf: float | None = 0.8
    det_class: str = "person"

    def is_confirmed(self) -> bool:
        return self.confirmed

    def to_ltrb(self, orig: bool = False) -> np.ndarray | None:
        return None if self.ltrb is None else np.asarray(self.ltrb)

    def get_det_conf(self) -> float | None:
        return self.det_conf

    def get_det_class(self) -> str:
        return self.det_class


class TestAdapter:
    def test_converts_confirmed_matched_tracks(self) -> None:
        (track,) = tracks_from_deepsort([RawTrack("7")], 640, 480)

        assert track.track_id == 7
        assert track.bbox == BBox(10, 20, 50, 80)
        assert track.class_name == "person"
        assert track.confidence == pytest.approx(0.8)

    @pytest.mark.parametrize(
        "raw",
        [
            RawTrack("1", confirmed=False),
            RawTrack("2", time_since_update=1),
            RawTrack("3", ltrb=None),
        ],
        ids=["tentative", "not-matched-this-frame", "no-box"],
    )
    def test_skips_tracks_that_should_not_be_drawn(self, raw: RawTrack) -> None:
        assert tracks_from_deepsort([raw], 640, 480) == []

    def test_clips_to_frame_and_tolerates_missing_confidence(self) -> None:
        raw = RawTrack("4", ltrb=[-10, -5, 700, 500], det_conf=None)

        (track,) = tracks_from_deepsort([raw], 640, 480)

        assert track.bbox == BBox(0, 0, 640, 480)
        assert track.confidence == 0.0


# ------------------------------------------------------- tracker (real lib)


def _tracker(n_init: int = 2) -> DeepSortTracker:
    return DeepSortTracker(DeepSortConfig(n_init=n_init, max_age=5), FakeEmbedder())


def _person(x: float, y: float = 40) -> Detection:
    return Detection(BBox(x, y, x + 30, y + 60), 0.9, 0, "person")


def test_is_a_tracker() -> None:
    assert isinstance(_tracker(), Tracker)


def test_moving_object_keeps_its_id() -> None:
    tracker, frame = _tracker(), blank_frame(320, 240)

    ids = [t.track_id for x in range(10, 70, 6) for t in tracker.update([_person(x)], frame)]

    assert ids, "track should be confirmed after n_init frames"
    assert len(set(ids)) == 1


def test_two_objects_get_two_stable_ids() -> None:
    tracker, frame = _tracker(), blank_frame(320, 240)
    history: list[set[int]] = []

    for step in range(6):
        tracks = tracker.update([_person(10 + 3 * step), _person(220 - 3 * step, 120)], frame)
        history.append({t.track_id for t in tracks})

    confirmed = [ids for ids in history if ids]
    assert all(len(ids) == 2 for ids in confirmed)
    assert len(set().union(*confirmed)) == 2


def test_object_reappearing_within_max_age_keeps_id() -> None:
    tracker, frame = _tracker(), blank_frame(320, 240)
    before = [tracker.update([_person(50)], frame) for _ in range(3)][-1]

    tracker.update([], frame)  # missed for one frame
    after = tracker.update([_person(52)], frame)

    assert before[0].track_id == after[0].track_id


def test_no_detections_gives_no_tracks() -> None:
    assert _tracker().update([], blank_frame()) == []


def test_reset_forgets_tracks() -> None:
    tracker, frame = _tracker(n_init=1), blank_frame(320, 240)
    for _ in range(3):
        tracker.update([_person(50)], frame)

    tracker.reset()
    tracker.update([_person(200)], frame)
    tracks = tracker.update([_person(200)], frame)

    assert [t.track_id for t in tracks] == [1]


def test_factory_has_deepsort() -> None:
    assert "deepsort" in TrackerFactory.registry.names()
    with pytest.raises(KeyError, match="available: bytetrack, deepsort, sort"):
        TrackerFactory.registry.get("magic")


# ------------------------------------------------- real MobileNet embedder


def test_crop_is_never_empty() -> None:
    frame = blank_frame(100, 80)

    assert crop(frame, BBox(100, 80, 100, 80)).size > 0
    assert crop(frame, BBox(10, 10, 10, 10)).shape[:2] == (1, 1)


def test_preprocess_shape() -> None:
    assert preprocess(blank_frame(37, 91)).shape == (3, 224, 224)


@pytest.fixture(scope="module")
def mobilenet() -> MobileNetEmbedder:
    return MobileNetEmbedder(device="cpu", batch_size=2)


def test_mobilenet_returns_one_vector_per_box(mobilenet: MobileNetEmbedder) -> None:
    frame = np.random.default_rng(0).integers(0, 255, (240, 320, 3), dtype=np.uint8)
    boxes = [BBox(0, 0, 50, 100), BBox(100, 50, 180, 200), BBox(5, 5, 5, 5)]

    vectors = mobilenet.embed(frame, boxes)

    assert len(vectors) == 3
    assert all(v.shape == (1280,) and v.dtype == np.float32 for v in vectors)
    assert not np.allclose(vectors[0], vectors[1])
    assert mobilenet.embed(frame, []) == []


def test_factory_builds_deepsort_with_real_embedder() -> None:
    tracker = TrackerFactory.create(TrackerConfig(), "cpu")

    assert isinstance(tracker, DeepSortTracker)

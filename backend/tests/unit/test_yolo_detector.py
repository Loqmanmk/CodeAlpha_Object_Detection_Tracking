from pathlib import Path

import numpy as np
import pytest

from tests.fakes import FakeBoxes, FakeResult, FakeYoloModel, blank_frame
from tracker.config import DetectorConfig
from tracker.core.detectors import DetectorFactory, YoloDetector, detections_from_result
from tracker.core.domain import BBox, Detection
from tracker.core.errors import DetectorError
from tracker.core.interfaces import Detector, Warmable
from tracker.core.registry import Registry

NAMES = {0: "person", 2: "car"}


class TestAdapter:
    def test_converts_boxes_to_detections(self) -> None:
        result = FakeResult(FakeBoxes([[1, 2, 30, 40], [5, 5, 9, 9]], [0.91, 0.42], [0, 2]))

        detections = detections_from_result(result, NAMES)

        assert [(d.bbox, d.class_id, d.class_name) for d in detections] == [
            (BBox(1, 2, 30, 40), 0, "person"),
            (BBox(5, 5, 9, 9), 2, "car"),
        ]
        assert [d.confidence for d in detections] == pytest.approx([0.91, 0.42])
        assert all(isinstance(d, Detection) for d in detections)

    def test_empty_or_missing_boxes(self) -> None:
        assert detections_from_result(FakeResult(FakeBoxes([], [], [])), NAMES) == []
        assert detections_from_result(FakeResult(None), NAMES) == []

    def test_unknown_class_id_falls_back_to_number(self) -> None:
        result = FakeResult(FakeBoxes([[0, 0, 1, 1]], [0.5], [77]))

        assert detections_from_result(result, NAMES)[0].class_name == "77"

    def test_accepts_tensor_like_objects(self) -> None:
        class TensorLike:
            def __init__(self, data: object) -> None:
                self._data = np.asarray(data)

            def cpu(self) -> TensorLike:
                return self

            def numpy(self) -> np.ndarray:
                return self._data

        boxes = FakeBoxes([[0, 0, 1, 1]], [0.5], [0])
        boxes.xyxy = TensorLike([[0, 0, 4, 4]])  # type: ignore[assignment]

        assert detections_from_result(FakeResult(boxes), NAMES)[0].bbox == BBox(0, 0, 4, 4)


def _detector(model: FakeYoloModel, classes: tuple[str, ...] = ()) -> YoloDetector:
    return YoloDetector(
        model, confidence=0.3, iou=0.5, image_size=320, device="cpu", classes=classes
    )


class TestYoloDetector:
    def test_satisfies_protocols(self) -> None:
        detector = _detector(FakeYoloModel())

        assert isinstance(detector, Detector)
        assert isinstance(detector, Warmable)

    def test_passes_config_and_class_ids_to_model(self) -> None:
        model = FakeYoloModel(FakeResult(FakeBoxes([[1, 1, 5, 5]], [0.8], [2])))

        detections = _detector(model, ("person", "car")).detect(blank_frame())

        call = model.calls[0]
        assert call["conf"] == 0.3
        assert call["iou"] == 0.5
        assert call["imgsz"] == 320
        assert call["device"] == "cpu"
        assert call["classes"] == [0, 2]
        assert call["verbose"] is False
        assert detections[0].class_name == "car"

    def test_no_class_filter_means_all_classes(self) -> None:
        model = FakeYoloModel()

        _detector(model).detect(blank_frame())

        assert model.calls[0]["classes"] is None

    def test_class_unknown_to_model_is_rejected(self) -> None:
        with pytest.raises(DetectorError, match="toaster"):
            _detector(FakeYoloModel(), ("toaster",))

    def test_warmup_runs_one_square_inference(self) -> None:
        model = FakeYoloModel()

        _detector(model).warmup()

        assert model.calls[0]["shape"] == (320, 320, 3)


class TestFactory:
    def test_yolo_is_registered(self) -> None:
        assert "yolo" in DetectorFactory.registry.names()

    def test_uses_registered_builder(self, tmp_path: Path) -> None:
        fake = _detector(FakeYoloModel())
        received: list[tuple[DetectorConfig, Path]] = []

        def builder(config: DetectorConfig, models_dir: Path) -> YoloDetector:
            received.append((config, models_dir))
            return fake

        original = DetectorFactory.registry
        DetectorFactory.registry = Registry("detector")
        DetectorFactory.registry.register("yolo", builder)
        try:
            assert DetectorFactory.create(DetectorConfig(), tmp_path) is fake
        finally:
            DetectorFactory.registry = original
        assert received[0][1] == tmp_path


class TestRegistry:
    def test_unknown_name_lists_choices(self) -> None:
        registry: Registry[int] = Registry("thing")
        registry.register("b", 2)
        registry.register("a", 1)

        with pytest.raises(KeyError, match="available: a, b"):
            registry.get("c")

    def test_duplicate_registration_is_rejected(self) -> None:
        registry: Registry[int] = Registry("thing")
        registry.decorator("a")(1)

        with pytest.raises(ValueError, match="already registered"):
            registry.register("a", 2)

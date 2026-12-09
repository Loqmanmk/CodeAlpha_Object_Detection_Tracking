"""Ultralytics YOLO detector.

Strategy (implements ``Detector``) + Adapter (turns ultralytics ``Results``
into our ``Detection`` dataclasses). Ultralytics is imported lazily so the
rest of the core, and the tests, never pay its import cost.
"""

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Protocol

import numpy as np
import numpy.typing as npt

from tracker.config import DetectorConfig
from tracker.core.domain import BBox, Detection, Frame
from tracker.core.errors import DetectorError
from tracker.logging_setup import get_logger

logger = get_logger(__name__)


class YoloModel(Protocol):
    """The slice of ``ultralytics.YOLO`` we rely on (lets tests use a fake)."""

    @property
    def names(self) -> Mapping[int, str]:
        """Class id -> class name."""
        ...

    def predict(self, source: Any = None, **kwargs: Any) -> Any:
        """Run inference and return one ``Results`` object per image."""
        ...


def _to_numpy(values: Any) -> npt.NDArray[np.float64]:
    """Accept torch tensors (``.cpu().numpy()``) or anything array-like."""
    if hasattr(values, "cpu"):
        values = values.cpu().numpy()
    return np.asarray(values, dtype=np.float64)


def detections_from_result(result: Any, names: Mapping[int, str]) -> list[Detection]:
    """Adapt one ultralytics ``Results`` object to ``list[Detection]``."""
    boxes = getattr(result, "boxes", None)
    if boxes is None or len(boxes) == 0:
        return []
    xyxy = _to_numpy(boxes.xyxy).reshape(-1, 4)
    confidences = np.clip(_to_numpy(boxes.conf).reshape(-1), 0.0, 1.0)
    class_ids = _to_numpy(boxes.cls).reshape(-1).astype(int)
    return [
        Detection(
            bbox=BBox(float(x1), float(y1), float(x2), float(y2)),
            confidence=float(conf),
            class_id=int(cls),
            class_name=names.get(int(cls), str(int(cls))),
        )
        for (x1, y1, x2, y2), conf, cls in zip(xyxy, confidences, class_ids, strict=True)
    ]


class YoloDetector:
    """Detects COCO objects with a pre-trained YOLO model."""

    def __init__(
        self,
        model: YoloModel,
        *,
        confidence: float,
        iou: float,
        image_size: int,
        device: str,
        classes: Sequence[str] = (),
    ) -> None:
        self._model = model
        self._names = dict(model.names)
        self._image_size = image_size
        self._predict_kwargs: dict[str, Any] = {
            "conf": confidence,
            "iou": iou,
            "imgsz": image_size,
            "device": device,
            "classes": self._class_ids(classes),
            "verbose": False,
        }

    def _class_ids(self, classes: Sequence[str]) -> list[int] | None:
        """Translate class names to model ids; ``None`` means every class."""
        if not classes:
            return None
        by_name = {name: idx for idx, name in self._names.items()}
        missing = [name for name in classes if name not in by_name]
        if missing:
            msg = f"The model does not know these classes: {', '.join(missing)}"
            raise DetectorError(msg)
        return [by_name[name] for name in classes]

    def detect(self, frame: Frame) -> list[Detection]:
        """Run the model on one BGR frame."""
        results = self._model.predict(frame, **self._predict_kwargs)
        if not results:
            return []
        return detections_from_result(results[0], self._names)

    def warmup(self) -> None:
        """Run one blank inference so the first real frame is not slow."""
        blank = np.zeros((self._image_size, self._image_size, 3), dtype=np.uint8)
        self.detect(blank)
        logger.info("detector_warmed_up", image_size=self._image_size)


def _resolve_device(device: str) -> str:
    if device != "auto":
        return device
    import torch  # noqa: PLC0415 - heavy import, only when "auto" is requested

    return "cuda" if torch.cuda.is_available() else "cpu"


def load_yolo_model(model_names: Sequence[str], weights_dir: Path) -> YoloModel:
    """Load the first model that works, downloading weights once into ``weights_dir``.

    The fallback (e.g. ``yolo11n``) keeps the app usable if the preferred
    weights cannot be downloaded or loaded.
    """
    from ultralytics.models import YOLO  # noqa: PLC0415 - lazy: very heavy import
    from ultralytics.utils import SETTINGS  # noqa: PLC0415

    SETTINGS.update({"sync": False})  # type: ignore[no-untyped-call]  # no telemetry
    weights_dir.mkdir(parents=True, exist_ok=True)
    for name in model_names:
        try:
            model: YoloModel = YOLO(str(weights_dir / name))
        except Exception as exc:  # any failure means "try the fallback"
            logger.warning("model_load_failed", model=name, error=type(exc).__name__)
            continue
        logger.info("model_loaded", model=name)
        return model
    msg = "Could not load the detection model. Check your internet connection and try again."
    raise DetectorError(msg)


def build_yolo_detector(config: DetectorConfig, models_dir: Path) -> YoloDetector:
    """Registry builder: config -> ready-to-use ``YoloDetector``."""
    names = [config.model] + ([config.fallback_model] if config.fallback_model else [])
    model = load_yolo_model(names, models_dir / "weights")
    return YoloDetector(
        model,
        confidence=config.confidence,
        iou=config.iou,
        image_size=config.image_size,
        device=_resolve_device(config.device),
        classes=config.classes,
    )

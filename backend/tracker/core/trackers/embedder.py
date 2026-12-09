"""Appearance embedder used by Deep SORT to re-identify objects.

deep-sort-realtime ships a MobileNetV2 feature extractor, but its loader
imports ``pkg_resources``, which no longer exists in Python 3.14 environments.
We reuse the package's network definition and bundled weights (no download)
and load them with ``importlib.resources`` instead. Running the embedder
ourselves also makes it a swappable Strategy, so tests can use a cheap fake.
"""

from collections.abc import Sequence
from importlib import resources
from typing import Any, Protocol

import cv2
import numpy as np
import numpy.typing as npt

from tracker.core.domain import BBox, Frame
from tracker.logging_setup import get_logger

logger = get_logger(__name__)

type Embedding = npt.NDArray[np.float32]

INPUT_SIZE = 224
_IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
_IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


class Embedder(Protocol):
    """Strategy: one appearance vector per box."""

    def embed(self, frame: Frame, boxes: Sequence[BBox]) -> list[Embedding]:
        """Return one feature vector per box, in the same order."""
        ...


def crop(frame: Frame, bbox: BBox) -> Frame:
    """Cut ``bbox`` out of ``frame``; never empty, even for degenerate boxes."""
    height, width = frame.shape[:2]
    x1, y1, x2, y2 = bbox.clip(width, height).to_int_xyxy()
    x1, y1 = min(x1, width - 1), min(y1, height - 1)
    return frame[y1 : max(y2, y1 + 1), x1 : max(x2, x1 + 1)]


def preprocess(image: Frame) -> npt.NDArray[np.float32]:
    """BGR crop -> normalised CHW float tensor data, as MobileNetV2 expects."""
    rgb = cv2.resize(image[..., ::-1], (INPUT_SIZE, INPUT_SIZE))
    normalised = (rgb.astype(np.float32) / 255.0 - _IMAGENET_MEAN) / _IMAGENET_STD
    return np.ascontiguousarray(normalised.transpose(2, 0, 1))


class MobileNetEmbedder:
    """MobileNetV2 bottleneck features (1280-d) for Deep SORT appearance matching."""

    def __init__(self, *, device: str = "cpu", half: bool = False, batch_size: int = 16) -> None:
        import torch  # noqa: PLC0415 - heavy import, only when the tracker is built
        from deep_sort_realtime.embedder.mobilenetv2_bottle import (  # noqa: PLC0415
            MobileNetV2_bottle,
        )

        weights = resources.files("deep_sort_realtime").joinpath(
            "embedder/weights/mobilenetv2_bottleneck_wts.pt"
        )
        with resources.as_file(weights) as path:
            state = torch.load(path, map_location=device, weights_only=True)
        model = MobileNetV2_bottle(input_size=INPUT_SIZE, width_mult=1.0)
        model.load_state_dict(state)
        model.eval().to(device)
        self._half = half and device.startswith("cuda")
        if self._half:
            model.half()
        self._torch: Any = torch
        self._model: Any = model
        self._device = device
        self._batch_size = batch_size
        logger.info("embedder_loaded", model="mobilenetv2", device=device, half=self._half)

    def embed(self, frame: Frame, boxes: Sequence[BBox]) -> list[Embedding]:
        """Extract features for every box in batches."""
        if not boxes:
            return []
        torch = self._torch
        inputs = np.stack([preprocess(crop(frame, box)) for box in boxes])
        features: list[Embedding] = []
        with torch.inference_mode():
            for start in range(0, len(inputs), self._batch_size):
                batch = torch.from_numpy(inputs[start : start + self._batch_size]).to(self._device)
                if self._half:
                    batch = batch.half()
                output = self._model(batch).float().cpu().numpy()
                features.extend(output.astype(np.float32))
        return features

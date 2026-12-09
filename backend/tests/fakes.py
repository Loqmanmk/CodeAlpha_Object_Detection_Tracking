"""Test doubles: no webcam, no model download."""

from collections.abc import Iterator, Mapping, Sequence
from types import TracebackType
from typing import Any, Self

import numpy as np

from tracker.core.domain import BBox, Detection, Frame, VideoFrame


def blank_frame(width: int = 64, height: int = 48, value: int = 0) -> Frame:
    return np.full((height, width, 3), value, dtype=np.uint8)


class FakeSource:
    """Yields ``count`` synthetic frames; records whether it was closed."""

    def __init__(self, count: int = 3, width: int = 64, height: int = 48) -> None:
        self._frames = [
            VideoFrame(index=i, timestamp=i / 10, image=blank_frame(width, height))
            for i in range(count)
        ]
        self.closed = False

    @property
    def fps(self) -> float | None:
        return 10.0

    def frames(self) -> Iterator[VideoFrame]:
        yield from self._frames

    def close(self) -> None:
        self.closed = True

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()


class FakeDetector:
    """Returns one box per frame that moves 2 px right each call."""

    def __init__(self) -> None:
        self.calls = 0
        self.warmed_up = False

    def detect(self, frame: Frame) -> list[Detection]:
        x = 5 + 2 * self.calls
        self.calls += 1
        return [Detection(BBox(x, 10, x + 20, 40), 0.9, 0, "person")]

    def warmup(self) -> None:
        self.warmed_up = True


class ListSink:
    """Collects every frame written to it."""

    def __init__(self) -> None:
        self.frames: list[Frame] = []
        self.closed = False

    def write(self, frame: Frame) -> None:
        self.frames.append(frame)

    def close(self) -> None:
        self.closed = True


# ------------------------------------------------- fake ultralytics objects


class FakeBoxes:
    def __init__(self, xyxy: Sequence[Sequence[float]], conf: Sequence[float], cls: Sequence[int]):
        self.xyxy = np.asarray(xyxy, dtype=np.float32).reshape(-1, 4)
        self.conf = np.asarray(conf, dtype=np.float32)
        self.cls = np.asarray(cls, dtype=np.float32)

    def __len__(self) -> int:
        return len(self.conf)


class FakeResult:
    def __init__(self, boxes: FakeBoxes | None) -> None:
        self.boxes = boxes


class FakeYoloModel:
    """Mimics ``ultralytics.YOLO``: ``names`` plus ``predict`` recording kwargs."""

    def __init__(self, result: FakeResult | None = None) -> None:
        self.names: Mapping[int, str] = {0: "person", 1: "bicycle", 2: "car"}
        self.result = result or FakeResult(FakeBoxes([], [], []))
        self.calls: list[dict[str, Any]] = []

    def predict(self, source: Any = None, **kwargs: Any) -> list[FakeResult]:
        self.calls.append({"shape": getattr(source, "shape", None), **kwargs})
        return [self.result]

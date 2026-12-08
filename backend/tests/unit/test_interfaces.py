"""Protocols are structural: plain classes satisfy them without inheriting."""

from collections.abc import Iterator, Mapping, Sequence
from types import TracebackType
from typing import Self

import numpy as np

from tracker.core.domain import BBox, Detection, Frame, Track, VideoFrame
from tracker.core.interfaces import (
    Analyzer,
    Detector,
    FrameSink,
    RenderContext,
    Renderer,
    Tracker,
    VideoSource,
    Warmable,
)


class _Source:
    @property
    def fps(self) -> float | None:
        return 30.0

    def frames(self) -> Iterator[VideoFrame]:
        yield VideoFrame(0, 0.0, np.zeros((2, 2, 3), dtype=np.uint8))

    def close(self) -> None:
        pass

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()


class _Detector:
    def detect(self, frame: Frame) -> list[Detection]:
        return [Detection(BBox(0, 0, 1, 1), 0.9, 0, "person")]


class _Tracker:
    def update(self, detections: Sequence[Detection], frame: Frame) -> list[Track]:
        return [Track(i, d.bbox, d.class_name, d.confidence) for i, d in enumerate(detections)]

    def reset(self) -> None:
        pass


class _Analyzer:
    @property
    def name(self) -> str:
        return "fake"

    def process(self, tracks: Sequence[Track], frame_idx: int, timestamp: float) -> None:
        pass

    def stats(self) -> Mapping[str, int | float]:
        return {}


class _Renderer:
    def render(self, frame: Frame, tracks: Sequence[Track], context: RenderContext) -> Frame:
        return frame.copy()


class _Sink:
    def write(self, frame: Frame) -> None:
        pass

    def close(self) -> None:
        pass


def test_plain_classes_satisfy_protocols() -> None:
    assert isinstance(_Source(), VideoSource)
    assert isinstance(_Detector(), Detector)
    assert isinstance(_Tracker(), Tracker)
    assert isinstance(_Analyzer(), Analyzer)
    assert isinstance(_Renderer(), Renderer)
    assert isinstance(_Sink(), FrameSink)


def test_optional_capability_is_detected_separately() -> None:
    assert not isinstance(_Detector(), Warmable)


def test_render_context_defaults() -> None:
    ctx = RenderContext()

    assert ctx.fps == 0.0
    assert dict(ctx.stats) == {}

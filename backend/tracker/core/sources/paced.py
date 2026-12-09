"""Decorator that plays a source no faster than real time.

Files are read as fast as the CPU allows, which is right for the CLI (finish
quickly) but wrong for a live dashboard (a fast machine would play the video
in fast-forward). Wrapping the source keeps the original class untouched.
"""

import time
from collections.abc import Callable, Iterator
from types import TracebackType
from typing import Self

from tracker.core.domain import VideoFrame
from tracker.core.interfaces import VideoSource


class PacedSource:
    """Decorator pattern: caps any ``VideoSource`` at its own frame rate."""

    def __init__(
        self,
        inner: VideoSource,
        *,
        max_fps: float | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._inner = inner
        rate = max_fps or inner.fps
        self._interval = 1.0 / rate if rate else 0.0
        self._clock = clock
        self._sleep = sleep

    @property
    def fps(self) -> float | None:
        """Same rate as the wrapped source."""
        return self._inner.fps

    def frames(self) -> Iterator[VideoFrame]:
        """Yield the inner frames, sleeping when ahead of schedule."""
        next_due = self._clock()
        for frame in self._inner.frames():
            delay = next_due - self._clock()
            if delay > 0:
                self._sleep(delay)
            # If processing is slower than real time, never try to catch up.
            next_due = max(next_due, self._clock()) + self._interval
            yield frame

    def close(self) -> None:
        """Close the wrapped source."""
        self._inner.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

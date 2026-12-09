"""Shared OpenCV capture logic for file, stream and webcam sources.

Template Method: subclasses only decide *what* to open and *which clock* to
use; reading, resizing, frame skipping and resource release live here once.
"""

import time
from collections.abc import Iterator
from types import TracebackType
from typing import Self, cast

import cv2

from tracker.core.domain import Frame, VideoFrame
from tracker.core.errors import SourceError
from tracker.logging_setup import get_logger

logger = get_logger(__name__)


def resize_to_width(image: Frame, max_width: int | None) -> Frame:
    """Downscale to ``max_width`` keeping the aspect ratio; never upscale.

    Smaller frames are the cheapest CPU speed-up: inference, tracking and
    encoding all scale with pixel count.
    """
    height, width = image.shape[:2]
    if max_width is None or width <= max_width:
        return image
    new_height = max(1, round(height * max_width / width))
    return cast("Frame", cv2.resize(image, (max_width, new_height), interpolation=cv2.INTER_AREA))


class OpenCvSource:
    """Base class for sources backed by ``cv2.VideoCapture``.

    The capture is opened in the constructor so an unreachable file or camera
    fails fast, before any model is loaded.
    """

    def __init__(
        self,
        target: str | int,
        *,
        description: str,
        resize_width: int | None = None,
        frame_skip: int = 0,
        live: bool = False,
        api_preference: int = cv2.CAP_ANY,
    ) -> None:
        self._description = description
        self._resize_width = resize_width
        self._stride = frame_skip + 1
        self._live = live
        self._capture: cv2.VideoCapture | None = cv2.VideoCapture(target, api_preference)
        if not self._capture.isOpened():
            self._capture.release()
            self._capture = None
            msg = f"Could not open {description}."
            raise SourceError(msg)
        logger.info(
            "source_opened",
            source=type(self).__name__,
            native_fps=self.native_fps,
            frame_skip=frame_skip,
        )

    @property
    def native_fps(self) -> float | None:
        """Frame rate reported by the container/device, if any."""
        if self._capture is None:
            return None
        fps = float(self._capture.get(cv2.CAP_PROP_FPS))
        return fps if fps > 0 else None

    @property
    def fps(self) -> float | None:
        """Rate at which this source *emits* frames, accounting for skipping."""
        native = self.native_fps
        return native / self._stride if native else None

    def frames(self) -> Iterator[VideoFrame]:
        """Yield frames until the end of the input or until ``close``."""
        native_fps = self.native_fps
        started = time.monotonic()
        index = 0
        while self._capture is not None:
            ok, image = self._capture.read()
            if not ok or image is None:
                break
            if index % self._stride == 0:
                yield VideoFrame(
                    index=index,
                    timestamp=self._timestamp(index, native_fps, started),
                    image=resize_to_width(cast("Frame", image), self._resize_width),
                )
            index += 1

    def _timestamp(self, index: int, native_fps: float | None, started: float) -> float:
        # Files use video time so dwell times are correct however fast we
        # process; live inputs use wall-clock time since opening.
        if self._live or native_fps is None:
            return time.monotonic() - started
        return index / native_fps

    def close(self) -> None:
        """Release the capture. Safe to call more than once."""
        if self._capture is not None:
            self._capture.release()
            self._capture = None
            logger.info("source_closed", source=type(self).__name__)

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

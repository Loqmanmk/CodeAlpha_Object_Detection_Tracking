"""Frames pushed by a browser (webcam over WebSocket).

Docker Desktop cannot reach the host camera, so the dashboard captures it
with ``getUserMedia`` and sends JPEG frames. This source turns those pushes
into the same ``VideoSource`` interface the pipeline already consumes, so
nothing downstream knows the camera is remote. It has no web-framework
dependency: the web layer just calls ``push_jpeg``.
"""

import contextlib
import queue
import threading
import time
from collections.abc import Iterator
from types import TracebackType
from typing import Self, cast

import cv2
import numpy as np

from tracker.core.domain import Frame, VideoFrame
from tracker.core.sources.base import resize_to_width
from tracker.logging_setup import get_logger

logger = get_logger(__name__)

_JPEG_MAGIC = b"\xff\xd8\xff"


class BrowserWebSocketSource:
    """Queue-backed source fed with JPEG bytes.

    Producer-Consumer with a size-1 queue: if inference is slower than the
    camera, older frames are dropped so the stream stays live instead of
    building a backlog of stale frames.
    """

    def __init__(
        self,
        *,
        resize_width: int | None = 640,
        max_frame_bytes: int = 1_000_000,
        max_dimension: int = 1920,
        poll_interval: float = 0.25,
    ) -> None:
        self._resize_width = resize_width
        self._max_frame_bytes = max_frame_bytes
        self._max_dimension = max_dimension
        self._poll_interval = poll_interval
        self._queue: queue.Queue[Frame] = queue.Queue(maxsize=1)
        self._closed = threading.Event()
        self.accepted = 0
        self.rejected = 0

    @property
    def fps(self) -> float | None:
        """Unknown: the browser decides how often it sends frames."""
        return None

    def push_jpeg(self, data: bytes) -> bool:
        """Decode and enqueue one frame; return ``False`` if it was rejected.

        Input comes from the network, so it is validated before decoding:
        size limit, JPEG signature, and maximum dimensions.
        """
        if self._closed.is_set():
            return False
        image = self._decode(data)
        if image is None:
            self.rejected += 1
            return False
        frame = resize_to_width(image, self._resize_width)
        try:
            self._queue.put_nowait(frame)
        except queue.Full:
            with contextlib.suppress(queue.Empty):
                self._queue.get_nowait()  # drop the stale frame
            self._queue.put_nowait(frame)
        self.accepted += 1
        return True

    def _decode(self, data: bytes) -> Frame | None:
        if not data or len(data) > self._max_frame_bytes or not data.startswith(_JPEG_MAGIC):
            return None
        image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            return None
        height, width = image.shape[:2]
        if max(height, width) > self._max_dimension:
            return None
        return cast("Frame", image)

    def frames(self) -> Iterator[VideoFrame]:
        """Yield frames as they arrive until ``close`` is called."""
        started = time.monotonic()
        index = 0
        while not self._closed.is_set():
            try:
                image = self._queue.get(timeout=self._poll_interval)
            except queue.Empty:
                continue
            yield VideoFrame(index=index, timestamp=time.monotonic() - started, image=image)
            index += 1

    def close(self) -> None:
        """Stop iteration; frames pushed afterwards are ignored. Idempotent."""
        if not self._closed.is_set():
            self._closed.set()
            logger.info("browser_source_closed", accepted=self.accepted, rejected=self.rejected)

    @property
    def closed(self) -> bool:
        """Whether ``close`` has been called."""
        return self._closed.is_set()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

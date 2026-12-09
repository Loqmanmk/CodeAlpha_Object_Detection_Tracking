"""MJPEG stream sink: hands encoded frames to any number of live viewers.

Producer-Consumer: the pipeline thread encodes each annotated frame once and
offers it to every viewer through a size-1 queue. A slow viewer only ever
sees the newest frame; it can never slow down processing or other viewers.
"""

import contextlib
import queue
import threading

import cv2

from tracker.core.domain import Frame
from tracker.logging_setup import get_logger

logger = get_logger(__name__)


class FrameSubscription:
    """One viewer's mailbox: holds at most the latest JPEG."""

    def __init__(self, owner: MjpegStreamSink) -> None:
        self._owner = owner
        self._queue: queue.Queue[bytes] = queue.Queue(maxsize=1)

    def offer(self, jpeg: bytes) -> None:
        """Replace whatever is waiting with ``jpeg``."""
        try:
            self._queue.put_nowait(jpeg)
        except queue.Full:
            with contextlib.suppress(queue.Empty):
                self._queue.get_nowait()
            self._queue.put_nowait(jpeg)

    def get(self, timeout: float) -> bytes | None:
        """Wait for the next frame; ``None`` on timeout (check ``closed`` to stop)."""
        try:
            return self._queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def close(self) -> None:
        """Stop receiving frames."""
        self._owner.unsubscribe(self)


class MjpegStreamSink:
    """``FrameSink`` that JPEG-encodes frames for live HTTP viewers."""

    def __init__(self, quality: int = 80) -> None:
        self._params = [cv2.IMWRITE_JPEG_QUALITY, quality]
        self._subscribers: set[FrameSubscription] = set()
        self._latest: bytes | None = None
        self._lock = threading.Lock()
        self._closed = False

    @property
    def latest(self) -> bytes | None:
        """The most recent encoded frame, if any."""
        return self._latest

    @property
    def closed(self) -> bool:
        """Whether the stream has ended."""
        return self._closed

    def subscribe(self) -> FrameSubscription:
        """Register a viewer; it immediately receives the latest frame, if any."""
        subscription = FrameSubscription(self)
        with self._lock:
            self._subscribers.add(subscription)
            if self._latest is not None:
                subscription.offer(self._latest)
        return subscription

    def unsubscribe(self, subscription: FrameSubscription) -> None:
        """Remove a viewer. Safe to call more than once."""
        with self._lock:
            self._subscribers.discard(subscription)

    @property
    def viewer_count(self) -> int:
        """Number of connected viewers."""
        with self._lock:
            return len(self._subscribers)

    def write(self, frame: Frame) -> None:
        """Encode once and offer the result to every viewer."""
        ok, buffer = cv2.imencode(".jpg", frame, self._params)
        if not ok:
            logger.warning("jpeg_encode_failed")
            return
        jpeg = buffer.tobytes()
        with self._lock:
            self._latest = jpeg
            subscribers = list(self._subscribers)
        for subscription in subscribers:
            subscription.offer(jpeg)

    def close(self) -> None:
        """Mark the stream as ended; viewers stop once they have the last frame."""
        self._closed = True

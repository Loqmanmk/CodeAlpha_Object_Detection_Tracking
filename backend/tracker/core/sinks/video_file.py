"""Writes annotated frames to a video file."""

from pathlib import Path
from typing import Literal

import cv2

from tracker.core.domain import Frame
from tracker.core.errors import SinkError
from tracker.logging_setup import get_logger

logger = get_logger(__name__)

DEFAULT_FPS = 25.0


class VideoFileSink:
    """Encodes frames into a video file.

    The writer is opened lazily on the first frame because the output size is
    only known then (the source may resize frames).
    """

    def __init__(
        self,
        path: Path,
        *,
        fps: float | None = None,
        codec: Literal["mp4v", "avc1", "XVID"] = "mp4v",
    ) -> None:
        self._path = path
        self._fps = fps if fps and fps > 0 else DEFAULT_FPS
        self._fourcc = cv2.VideoWriter.fourcc(*codec)
        self._writer: cv2.VideoWriter | None = None
        self._size: tuple[int, int] | None = None
        self._frames = 0

    @property
    def path(self) -> Path:
        """Where the video is written."""
        return self._path

    @property
    def frames_written(self) -> int:
        """Number of frames encoded so far."""
        return self._frames

    def write(self, frame: Frame) -> None:
        """Append one frame (all frames must share the first frame's size)."""
        height, width = frame.shape[:2]
        size = (width, height)
        writer = self._writer if self._writer is not None else self._open(size)
        if size != self._size:
            frame = cv2.resize(frame, self._size or size)  # type: ignore[assignment]
        writer.write(frame)
        self._frames += 1

    def _open(self, size: tuple[int, int]) -> cv2.VideoWriter:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        writer = cv2.VideoWriter(str(self._path), self._fourcc, self._fps, size)
        if not writer.isOpened():
            msg = f"Could not create the output video {self._path.name}."
            raise SinkError(msg)
        self._writer = writer
        self._size = size
        logger.info("video_writer_opened", path=str(self._path), fps=self._fps, size=size)
        return writer

    def close(self) -> None:
        """Finalise the file. Safe to call more than once."""
        if self._writer is not None:
            self._writer.release()
            self._writer = None
            logger.info("video_writer_closed", path=str(self._path), frames=self._frames)

"""Video file source: the default, works everywhere including Docker."""

from pathlib import Path

from tracker.core.errors import SourceError
from tracker.core.sources.base import OpenCvSource


class FileSource(OpenCvSource):
    """Reads frames from a local video file (mp4, avi, mov, webm...)."""

    def __init__(self, path: Path, *, resize_width: int | None = None, frame_skip: int = 0) -> None:
        if not path.is_file():
            msg = f"Video file not found: {path}"
            raise SourceError(msg)
        super().__init__(
            str(path),
            description=f"video file {path.name}",
            resize_width=resize_width,
            frame_skip=frame_skip,
        )

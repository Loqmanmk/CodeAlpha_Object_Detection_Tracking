"""Factory: builds the configured video source."""

from tracker.config import SourceConfig
from tracker.core.errors import SourceError
from tracker.core.interfaces import VideoSource
from tracker.core.sources.file import FileSource
from tracker.core.sources.stream import StreamSource
from tracker.core.sources.webcam import WebcamSource


def create_source(config: SourceConfig) -> VideoSource:
    """Open the source described by ``config`` (fails fast if unreachable)."""
    match config.kind:
        case "file":
            if config.path is None:  # guarded by config validation; kept for type narrowing
                msg = "No video file configured."
                raise SourceError(msg)
            return FileSource(
                config.path, resize_width=config.resize_width, frame_skip=config.frame_skip
            )
        case "stream":
            if config.url is None:
                msg = "No stream address configured."
                raise SourceError(msg)
            return StreamSource(
                config.url, resize_width=config.resize_width, frame_skip=config.frame_skip
            )
        case "webcam":
            return WebcamSource(
                config.device_index,
                resize_width=config.resize_width,
                frame_skip=config.frame_skip,
            )
        case "browser":
            msg = "The browser camera is only available from the web dashboard."
            raise SourceError(msg)

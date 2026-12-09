"""Video sources: everything that produces frames."""

from tracker.core.sources.factory import create_source
from tracker.core.sources.file import FileSource
from tracker.core.sources.stream import StreamSource
from tracker.core.sources.webcam import WebcamSource

__all__ = ["FileSource", "StreamSource", "WebcamSource", "create_source"]

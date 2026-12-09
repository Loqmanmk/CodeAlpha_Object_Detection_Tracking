"""Video sources: everything that produces frames."""

from tracker.core.sources.browser_ws import BrowserWebSocketSource
from tracker.core.sources.factory import create_source
from tracker.core.sources.file import FileSource
from tracker.core.sources.paced import PacedSource
from tracker.core.sources.stream import StreamSource
from tracker.core.sources.webcam import WebcamSource

__all__ = [
    "BrowserWebSocketSource",
    "FileSource",
    "PacedSource",
    "StreamSource",
    "WebcamSource",
    "create_source",
]

"""Network stream source (RTSP / HTTP / HTTPS)."""

from urllib.parse import urlparse

import cv2

from tracker.core.errors import SourceError
from tracker.core.sources.base import OpenCvSource

ALLOWED_SCHEMES = frozenset({"rtsp", "http", "https"})


class StreamSource(OpenCvSource):
    """Reads a live network stream through FFmpeg.

    The scheme allow-list is re-checked here (not only in config) so no code
    path can hand OpenCV a ``file://`` or other local URL.
    """

    def __init__(self, url: str, *, resize_width: int | None = None, frame_skip: int = 0) -> None:
        parsed = urlparse(url)
        if parsed.scheme not in ALLOWED_SCHEMES or not parsed.netloc:
            msg = "Stream address must start with rtsp://, http:// or https://."
            raise SourceError(msg)
        super().__init__(
            url,
            description=f"stream at {parsed.hostname}",
            resize_width=resize_width,
            frame_skip=frame_skip,
            live=True,
            api_preference=cv2.CAP_FFMPEG,
        )

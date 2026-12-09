"""Direct webcam source (Linux only, via ``--device /dev/videoN``).

Docker Desktop on Windows/macOS cannot reach the host camera; there the
browser webcam (sent over WebSocket in web mode) is the supported path.
"""

from tracker.core.sources.base import OpenCvSource


class WebcamSource(OpenCvSource):
    """Reads frames from a local camera device."""

    def __init__(
        self, device_index: int = 0, *, resize_width: int | None = None, frame_skip: int = 0
    ) -> None:
        super().__init__(
            device_index,
            description=f"camera {device_index} (on Windows/macOS, use the browser camera instead)",
            resize_width=resize_width,
            frame_skip=frame_skip,
            live=True,
        )

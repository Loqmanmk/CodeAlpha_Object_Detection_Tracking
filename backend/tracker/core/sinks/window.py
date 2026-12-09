"""Live OpenCV window, only usable outside Docker with a GUI build of OpenCV."""

from collections.abc import Callable

import cv2

from tracker.core.domain import Frame
from tracker.core.errors import SinkError

_QUIT_KEYS = frozenset({ord("q"), 27})  # q or Esc


def gui_available() -> bool:
    """Whether this OpenCV build can open windows (the headless build cannot)."""
    for line in cv2.getBuildInformation().splitlines():
        if line.strip().startswith("GUI:"):
            return line.split(":", 1)[1].strip().upper() != "NONE"
    return False


class WindowSink:
    """Shows frames in a window; pressing ``q`` or ``Esc`` calls ``on_quit``."""

    def __init__(self, title: str = "Detection", on_quit: Callable[[], None] | None = None) -> None:
        if not gui_available():
            msg = (
                "A live window is not available here (for example inside Docker). "
                "The annotated video is still saved to the outputs folder."
            )
            raise SinkError(msg)
        self._title = title
        self.on_quit = on_quit
        """Called when the user presses ``q``/``Esc``; settable after construction."""
        self._open = False

    def write(self, frame: Frame) -> None:
        """Display one frame and poll the keyboard."""
        cv2.imshow(self._title, frame)
        self._open = True
        if (cv2.waitKey(1) & 0xFF) in _QUIT_KEYS and self.on_quit is not None:
            self.on_quit()

    def close(self) -> None:
        """Close the window. Safe to call more than once."""
        if self._open:
            cv2.destroyWindow(self._title)
            self._open = False

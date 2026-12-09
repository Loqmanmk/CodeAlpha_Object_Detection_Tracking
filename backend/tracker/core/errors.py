"""Exceptions raised by the core, each carrying a user-friendly message.

Callers (CLI, web layer) can show ``str(error)`` to people directly: messages
never include stack traces or internal paths beyond what the user supplied.
"""


class TrackerError(Exception):
    """Base class for every expected, user-facing failure in the core."""


class SourceError(TrackerError):
    """A video source could not be opened or read."""


class DetectorError(TrackerError):
    """A detection model could not be loaded or run."""


class SinkError(TrackerError):
    """An output (window, video file, stream) could not be written."""

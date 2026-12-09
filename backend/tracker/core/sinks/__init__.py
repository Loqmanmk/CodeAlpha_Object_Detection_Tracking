"""Sinks: where annotated frames go."""

from tracker.core.sinks.video_file import VideoFileSink
from tracker.core.sinks.window import WindowSink, gui_available

__all__ = ["VideoFileSink", "WindowSink", "gui_available"]

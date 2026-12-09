"""Sinks: where annotated frames and events go."""

from tracker.core.sinks.csv_logger import CsvEventLogger
from tracker.core.sinks.video_file import VideoFileSink
from tracker.core.sinks.window import WindowSink, gui_available

__all__ = ["CsvEventLogger", "VideoFileSink", "WindowSink", "gui_available"]

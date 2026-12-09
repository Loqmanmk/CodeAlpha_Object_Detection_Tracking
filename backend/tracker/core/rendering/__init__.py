"""Rendering: drawing annotations on frames."""

from tracker.core.rendering.colors import color_for_id, readable_text_color
from tracker.core.rendering.renderer import OpenCvRenderer

__all__ = ["OpenCvRenderer", "color_for_id", "readable_text_color"]

"""OpenCV renderer: the only component that draws on frames."""

from collections.abc import Sequence

import cv2

from tracker.config import RenderingConfig
from tracker.core.domain import BBox, Frame, Track
from tracker.core.interfaces import RenderContext
from tracker.core.rendering.colors import ColorBGR, color_for_id, readable_text_color

_FONT = cv2.FONT_HERSHEY_SIMPLEX


class OpenCvRenderer:
    """Draws boxes and labels; styling comes entirely from ``RenderingConfig``."""

    def __init__(self, config: RenderingConfig) -> None:
        self._config = config
        self._text_thickness = max(1, config.box_thickness - 1)

    def render(self, frame: Frame, tracks: Sequence[Track], context: RenderContext) -> Frame:
        """Return an annotated copy; the input frame is never modified."""
        canvas = frame.copy()
        for detection in context.detections:
            color = color_for_id(detection.class_id, self._config.palette_seed)
            self._draw_box(
                canvas,
                detection.bbox,
                color,
                self._label(detection.class_name, detection.confidence),
            )
        for track in tracks:
            color = color_for_id(track.track_id, self._config.palette_seed)
            label = self._label(f"#{track.track_id} {track.class_name}", track.confidence)
            self._draw_box(canvas, track.bbox, color, label)
        return canvas

    def _label(self, text: str, confidence: float) -> str:
        return f"{text} {confidence:.2f}" if self._config.show_confidence else text

    def _draw_box(self, canvas: Frame, bbox: BBox, color: ColorBGR, label: str) -> None:
        height, width = canvas.shape[:2]
        x1, y1, x2, y2 = bbox.clip(width, height).to_int_xyxy()
        cv2.rectangle(canvas, (x1, y1), (x2, y2), color, self._config.box_thickness, cv2.LINE_AA)
        self._draw_label(canvas, (x1, y1), label, color)

    def _draw_label(
        self, canvas: Frame, anchor: tuple[int, int], text: str, background: ColorBGR
    ) -> None:
        scale = self._config.font_scale
        (text_w, text_h), baseline = cv2.getTextSize(text, _FONT, scale, self._text_thickness)
        pad = 3
        x, y = anchor
        # Put the label above the box, or inside it when the box touches the top edge.
        top = y - text_h - baseline - 2 * pad
        if top < 0:
            top = y
        bottom = top + text_h + baseline + 2 * pad
        cv2.rectangle(canvas, (x, top), (x + text_w + 2 * pad, bottom), background, cv2.FILLED)
        cv2.putText(
            canvas,
            text,
            (x + pad, bottom - baseline - pad),
            _FONT,
            scale,
            readable_text_color(background),
            self._text_thickness,
            cv2.LINE_AA,
        )

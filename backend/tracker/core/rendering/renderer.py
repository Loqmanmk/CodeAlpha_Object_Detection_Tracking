"""OpenCV renderer: the only component that draws on frames."""

from collections.abc import Sequence

import cv2
import numpy as np

from tracker.config import RenderingConfig
from tracker.core.domain import BBox, Frame, Point, Track
from tracker.core.interfaces import RenderContext
from tracker.core.rendering.colors import ColorBGR, color_for_id, readable_text_color

_FONT = cv2.FONT_HERSHEY_SIMPLEX
_BADGE_BACKGROUND: ColorBGR = (24, 24, 24)
_BADGE_OPACITY = 0.65


class OpenCvRenderer:
    """Draws trails, boxes, labels and the FPS badge.

    Styling comes entirely from ``RenderingConfig``. Drawing order matters:
    trails first so boxes and labels stay readable on top of them.
    """

    def __init__(self, config: RenderingConfig) -> None:
        self._config = config
        self._text_thickness = max(1, config.box_thickness - 1)

    def render(self, frame: Frame, tracks: Sequence[Track], context: RenderContext) -> Frame:
        """Return an annotated copy; the input frame is never modified."""
        canvas = frame.copy()
        seed = self._config.palette_seed
        for track in tracks:
            trail = context.trails.get(track.track_id)
            if trail:
                self._draw_trail(canvas, trail, color_for_id(track.track_id, seed))
        for detection in context.detections:
            self._draw_box(
                canvas,
                detection.bbox,
                color_for_id(detection.class_id, seed),
                self._label(detection.class_name, detection.confidence),
            )
        for track in tracks:
            label = self._label(f"#{track.track_id} {track.class_name}", track.confidence)
            self._draw_box(canvas, track.bbox, color_for_id(track.track_id, seed), label)
        if self._config.show_fps:
            self._draw_badge(canvas, f"FPS {context.fps:4.1f}")
        return canvas

    def _label(self, text: str, confidence: float) -> str:
        return f"{text} {confidence:.2f}" if self._config.show_confidence else text

    def _draw_trail(self, canvas: Frame, trail: Sequence[Point], color: ColorBGR) -> None:
        # Older segments are thinner, so the direction of motion is visible.
        count = len(trail)
        max_thickness = self._config.box_thickness + 1
        for i in range(1, count):
            thickness = max(1, round(max_thickness * i / count))
            start = (round(trail[i - 1].x), round(trail[i - 1].y))
            end = (round(trail[i].x), round(trail[i].y))
            cv2.line(canvas, start, end, color, thickness, cv2.LINE_AA)

    def _draw_box(self, canvas: Frame, bbox: BBox, color: ColorBGR, label: str) -> None:
        height, width = canvas.shape[:2]
        x1, y1, x2, y2 = bbox.clip(width, height).to_int_xyxy()
        cv2.rectangle(canvas, (x1, y1), (x2, y2), color, self._config.box_thickness, cv2.LINE_AA)
        self._draw_label(canvas, (x1, y1), label, color)

    def _text_box(self, text: str) -> tuple[int, int, int]:
        (text_w, text_h), baseline = cv2.getTextSize(
            text, _FONT, self._config.font_scale, self._text_thickness
        )
        return text_w, text_h, baseline

    def _draw_label(
        self, canvas: Frame, anchor: tuple[int, int], text: str, background: ColorBGR
    ) -> None:
        text_w, text_h, baseline = self._text_box(text)
        pad = 3
        x, y = anchor
        # Keep the whole label on screen when the box touches the right edge.
        x = max(0, min(x, canvas.shape[1] - text_w - 2 * pad))
        # Put the label above the box, or inside it when the box touches the top edge.
        top = y - text_h - baseline - 2 * pad
        if top < 0:
            top = y
        bottom = top + text_h + baseline + 2 * pad
        cv2.rectangle(canvas, (x, top), (x + text_w + 2 * pad, bottom), background, cv2.FILLED)
        self._put_text(
            canvas, text, (x + pad, bottom - baseline - pad), readable_text_color(background)
        )

    def _draw_badge(self, canvas: Frame, text: str) -> None:
        """Semi-transparent dark badge in the top-left corner."""
        text_w, text_h, baseline = self._text_box(text)
        pad, margin = 6, 8
        x1, y1 = margin, margin
        x2 = min(canvas.shape[1], x1 + text_w + 2 * pad)
        y2 = min(canvas.shape[0], y1 + text_h + baseline + 2 * pad)
        region = canvas[y1:y2, x1:x2]
        overlay = np.full_like(region, _BADGE_BACKGROUND)
        cv2.addWeighted(overlay, _BADGE_OPACITY, region, 1 - _BADGE_OPACITY, 0, dst=region)
        self._put_text(canvas, text, (x1 + pad, y2 - baseline - pad), self._config.text_color)

    def _put_text(self, canvas: Frame, text: str, origin: tuple[int, int], color: ColorBGR) -> None:
        cv2.putText(
            canvas,
            text,
            origin,
            _FONT,
            self._config.font_scale,
            color,
            self._text_thickness,
            cv2.LINE_AA,
        )

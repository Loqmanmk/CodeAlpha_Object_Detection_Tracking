"""OpenCV renderer: the only component that draws on frames."""

import math
from collections.abc import Sequence

import cv2
import numpy as np

from tracker.config import RenderingConfig
from tracker.core.domain import BBox, Frame, LineOverlay, Point, Track, ZoneOverlay
from tracker.core.interfaces import RenderContext
from tracker.core.rendering.colors import ColorBGR, color_for_id, readable_text_color

_FONT = cv2.FONT_HERSHEY_SIMPLEX
_BADGE_BACKGROUND: ColorBGR = (24, 24, 24)
_BADGE_OPACITY = 0.65
_ARROW_LENGTH = 28
_ZONE_FILL_OPACITY = 0.18


class OpenCvRenderer:
    """Draws counting lines, trails, boxes, labels and the FPS/count badges.

    Styling comes entirely from ``RenderingConfig``. Drawing order matters:
    lines and trails first so boxes and labels stay readable on top of them.
    """

    def __init__(self, config: RenderingConfig) -> None:
        self._config = config
        self._text_thickness = max(1, config.box_thickness - 1)

    def render(self, frame: Frame, tracks: Sequence[Track], context: RenderContext) -> Frame:
        """Return an annotated copy; the input frame is never modified."""
        canvas = frame.copy()
        seed = self._config.palette_seed
        for zone in context.zones:
            self._draw_zone(canvas, zone)
        for line in context.lines:
            self._draw_counting_line(canvas, line)
        dwell: dict[int, float] = {}
        for zone in context.zones:
            for track_id, seconds in zone.dwell_by_track.items():
                dwell[track_id] = max(seconds, dwell.get(track_id, 0.0))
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
            if track.track_id in dwell:
                label += f" {dwell[track.track_id]:.0f}s"  # time spent in a zone
            self._draw_box(canvas, track.bbox, color_for_id(track.track_id, seed), label)
        badges = [f"FPS {context.fps:4.1f}"] if self._config.show_fps else []
        prefix_ids = len(context.lines) > 1
        badges += [
            f"{line.line_id + ': ' if prefix_ids else ''}IN {line.in_count}  OUT {line.out_count}"
            for line in context.lines
        ]
        self._draw_badges(canvas, badges)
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

    def _draw_badges(self, canvas: Frame, rows: Sequence[str]) -> None:
        """Stack semi-transparent dark badges in the top-left corner."""
        pad, margin, gap = 6, 8, 4
        y1 = margin
        for text in rows:
            text_w, text_h, baseline = self._text_box(text)
            x1 = margin
            x2 = min(canvas.shape[1], x1 + text_w + 2 * pad)
            y2 = min(canvas.shape[0], y1 + text_h + baseline + 2 * pad)
            if y2 <= y1 or x2 <= x1:
                return  # frame too small for more badges
            region = canvas[y1:y2, x1:x2]
            overlay = np.full_like(region, _BADGE_BACKGROUND)
            cv2.addWeighted(overlay, _BADGE_OPACITY, region, 1 - _BADGE_OPACITY, 0, dst=region)
            self._put_text(canvas, text, (x1 + pad, y2 - baseline - pad), self._config.text_color)
            y1 = y2 + gap

    def _draw_zone(self, canvas: Frame, zone: ZoneOverlay) -> None:
        """Translucent fill, solid outline, and a label with how many are inside."""
        height, width = canvas.shape[:2]
        points = np.array(
            [[round(p.x * width), round(p.y * height)] for p in zone.polygon], dtype=np.int32
        )
        color = self._config.zone_color
        fill = canvas.copy()
        cv2.fillPoly(fill, [points], color)
        cv2.addWeighted(fill, _ZONE_FILL_OPACITY, canvas, 1 - _ZONE_FILL_OPACITY, 0, dst=canvas)
        cv2.polylines(canvas, [points], True, color, self._config.box_thickness, cv2.LINE_AA)
        # Bottom-left corner, inside the zone: labels of objects (drawn above
        # their boxes) rarely reach there, so the two do not cover each other.
        bottom_left = points[np.argmax(points[:, 1] - points[:, 0])]
        name = zone.zone_id.replace("_", " ").replace("-", " ").capitalize()
        self._draw_label(
            canvas,
            (int(bottom_left[0]) + self._config.box_thickness, int(bottom_left[1])),
            f"{name}: {zone.inside} inside",
            color,
        )

    def _draw_counting_line(self, canvas: Frame, line: LineOverlay) -> None:
        """Draw the line, its end points, and an arrow pointing to the "in" side."""
        height, width = canvas.shape[:2]
        start = (round(line.start.x * width), round(line.start.y * height))
        end = (round(line.end.x * width), round(line.end.y * height))
        color = self._config.line_color
        cv2.line(canvas, start, end, color, self._config.box_thickness + 1, cv2.LINE_AA)
        for point in (start, end):
            cv2.circle(canvas, point, self._config.box_thickness + 3, color, cv2.FILLED)
        dx, dy = end[0] - start[0], end[1] - start[1]
        length = math.hypot(dx, dy)
        if length == 0:
            return
        # (-dy, dx) is the right-hand normal in image coordinates: the "in" side.
        nx, ny = -dy / length, dx / length
        mid = ((start[0] + end[0]) // 2, (start[1] + end[1]) // 2)
        tip = (round(mid[0] + nx * _ARROW_LENGTH), round(mid[1] + ny * _ARROW_LENGTH))
        cv2.arrowedLine(canvas, mid, tip, color, self._config.box_thickness, cv2.LINE_AA, 0, 0.35)
        self._put_text(canvas, "IN", (tip[0] + 4, tip[1] + 4), color)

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

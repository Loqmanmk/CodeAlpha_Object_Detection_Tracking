"""Deterministic, well-separated colours for ids and classes.

Golden-ratio hue stepping gives neighbouring ids very different hues, so two
people walking side by side never share a similar colour, and the same id
keeps its colour for the whole video.
"""

import colorsys

type ColorBGR = tuple[int, int, int]

_GOLDEN_RATIO_CONJUGATE = 0.618033988749895


def color_for_id(identifier: int, seed: int = 0) -> ColorBGR:
    """Return a stable, saturated BGR colour for an integer id."""
    hue = (identifier * _GOLDEN_RATIO_CONJUGATE + seed * 0.1) % 1.0
    red, green, blue = colorsys.hsv_to_rgb(hue, 0.75, 0.95)
    return (round(blue * 255), round(green * 255), round(red * 255))


def _relative_luminance(color: ColorBGR) -> float:
    def channel(value: int) -> float:
        c = value / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    blue, green, red = color
    return 0.2126 * channel(red) + 0.7152 * channel(green) + 0.0722 * channel(blue)


def readable_text_color(background: ColorBGR) -> ColorBGR:
    """Black or white, whichever has the higher WCAG contrast on ``background``."""
    luminance = _relative_luminance(background)
    contrast_black = (luminance + 0.05) / 0.05
    contrast_white = 1.05 / (luminance + 0.05)
    return (0, 0, 0) if contrast_black >= contrast_white else (255, 255, 255)

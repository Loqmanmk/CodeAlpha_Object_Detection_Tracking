"""Pure 2-D geometry used by the analyzers (no OpenCV, no state).

Works in any coordinate system, including normalised ``[0, 1]`` image
coordinates: scaling x and y by positive factors preserves which side of a
line a point is on, and whether two segments intersect.
"""

from collections.abc import Sequence

from tracker.core.domain import Point

EPSILON = 1e-12


def cross(origin: Point, a: Point, b: Point) -> float:
    """Z component of ``(a - origin) x (b - origin)``."""
    return (a.x - origin.x) * (b.y - origin.y) - (a.y - origin.y) * (b.x - origin.x)


def side_of_line(point: Point, start: Point, end: Point) -> int:
    """Which side of the directed line ``start -> end`` the point is on.

    Returns ``+1``, ``-1`` or ``0`` (on the line). In image coordinates
    (y pointing down), ``+1`` is the right-hand side when walking from
    ``start`` to ``end``.
    """
    value = cross(start, end, point)
    if abs(value) <= EPSILON:
        return 0
    return 1 if value > 0 else -1


def _on_segment(point: Point, start: Point, end: Point) -> bool:
    """Whether a point already known to be collinear lies within the segment."""
    return (
        min(start.x, end.x) - EPSILON <= point.x <= max(start.x, end.x) + EPSILON
        and min(start.y, end.y) - EPSILON <= point.y <= max(start.y, end.y) + EPSILON
    )


def segments_intersect(p1: Point, p2: Point, q1: Point, q2: Point) -> bool:
    """Whether segment ``p1-p2`` touches or crosses segment ``q1-q2`` (inclusive)."""
    d1 = side_of_line(p1, q1, q2)
    d2 = side_of_line(p2, q1, q2)
    d3 = side_of_line(q1, p1, p2)
    d4 = side_of_line(q2, p1, p2)
    if d1 * d2 < 0 and d3 * d4 < 0:
        return True
    return (
        (d1 == 0 and _on_segment(p1, q1, q2))
        or (d2 == 0 and _on_segment(p2, q1, q2))
        or (d3 == 0 and _on_segment(q1, p1, p2))
        or (d4 == 0 and _on_segment(q2, p1, p2))
    )


def normalize(point: Point, width: int, height: int) -> Point:
    """Pixel coordinates -> ``[0, 1]`` coordinates relative to the frame."""
    return Point(point.x / width, point.y / height)


def point_in_polygon(point: Point, polygon: Sequence[Point]) -> bool:
    """Whether ``point`` is inside ``polygon`` (ray casting; edges count as inside).

    Works for any simple polygon, convex or not. Points exactly on an edge are
    inside, so an object standing on a zone's border is not counted as leaving.
    """
    count = len(polygon)
    if count < 3:
        return False
    inside = False
    for i in range(count):
        a, b = polygon[i], polygon[(i + 1) % count]
        if side_of_line(point, a, b) == 0 and _on_segment(point, a, b):
            return True
        if (a.y > point.y) != (b.y > point.y):
            crossing_x = a.x + (point.y - a.y) * (b.x - a.x) / (b.y - a.y)
            if point.x < crossing_x:
                inside = not inside
    return inside

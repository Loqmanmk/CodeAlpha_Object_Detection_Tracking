import pytest

from tracker.core.analyzers.geometry import normalize, segments_intersect, side_of_line
from tracker.core.domain import Point

A, B = Point(0, 0), Point(10, 0)  # horizontal line, walking +x


class TestSideOfLine:
    def test_below_is_right_hand_side_in_image_coordinates(self) -> None:
        assert side_of_line(Point(5, 3), A, B) == 1  # y grows downward

    def test_above_is_left_hand_side(self) -> None:
        assert side_of_line(Point(5, -3), A, B) == -1

    def test_on_the_line(self) -> None:
        assert side_of_line(Point(5, 0), A, B) == 0
        assert side_of_line(Point(50, 0), A, B) == 0  # infinite line

    def test_reversing_the_line_flips_the_side(self) -> None:
        assert side_of_line(Point(5, 3), B, A) == -1


class TestSegmentsIntersect:
    @pytest.mark.parametrize(
        ("p1", "p2", "expected"),
        [
            pytest.param(Point(5, -1), Point(5, 1), True, id="proper-crossing"),
            pytest.param(Point(5, -1), Point(5, 0), True, id="ends-on-line"),
            pytest.param(Point(10, -1), Point(10, 1), True, id="through-end-point"),
            pytest.param(Point(11, -1), Point(11, 1), False, id="beyond-the-end"),
            pytest.param(Point(0, 1), Point(10, 1), False, id="parallel"),
            pytest.param(Point(5, 1), Point(6, 2), False, id="same-side"),
            pytest.param(Point(2, 0), Point(8, 0), True, id="collinear-overlap"),
            pytest.param(Point(12, 0), Point(15, 0), False, id="collinear-disjoint"),
        ],
    )
    def test_cases(self, p1: Point, p2: Point, expected: bool) -> None:
        assert segments_intersect(p1, p2, A, B) is expected
        assert segments_intersect(A, B, p1, p2) is expected  # symmetric


def test_normalize() -> None:
    assert normalize(Point(320, 120), 640, 480) == Point(0.5, 0.25)

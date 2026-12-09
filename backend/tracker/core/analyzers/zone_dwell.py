"""Zone dwell time: how long each track stays inside a polygon.

Rules (each covered by a unit test):

* A track is inside when the bottom-centre of its box (where it touches the
  ground) is inside the polygon, in normalised coordinates. Points on the
  border count as inside, so standing on the edge is not "leaving".
* Entering publishes ``ZoneEntered``; leaving publishes ``ZoneExited`` with the
  dwell time, measured on the source's clock (video time for files).
* A track that disappears is closed at the moment it was last seen, so time
  spent waiting to forget it is not counted as dwell.
* Stats per zone: how many are inside now, completed visits, average and
  longest dwell.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from tracker.config import ZoneDwellConfig
from tracker.core.analyzers.geometry import normalize, point_in_polygon
from tracker.core.domain import FrameInfo, Point, Track, ZoneEntered, ZoneExited, ZoneOverlay
from tracker.core.interfaces import EventPublisher
from tracker.logging_setup import get_logger

logger = get_logger(__name__)


@dataclass(slots=True)
class _Visit:
    class_name: str
    entered_at: float
    last_seen_at: float
    last_seen_tick: int


@dataclass(slots=True)
class _ZoneState:
    polygon: tuple[Point, ...]
    inside: dict[int, _Visit]
    visits: int = 0
    total_dwell: float = 0.0
    longest_dwell: float = 0.0


class ZoneDwell:
    """Measures time spent in each configured zone and publishes enter/exit events."""

    def __init__(
        self,
        config: ZoneDwellConfig,
        publisher: EventPublisher,
        *,
        forget_after: int = 30,
    ) -> None:
        self._publisher = publisher
        self._forget_after = max(1, forget_after)
        self._zones: dict[str, _ZoneState] = {
            zone.id: _ZoneState(tuple(Point(*xy) for xy in zone.polygon), {})
            for zone in config.zones
        }
        self._tick = 0
        self._now = 0.0

    @property
    def name(self) -> str:
        """Identifier used to prefix stats keys."""
        return "zone_dwell"

    def process(self, tracks: Sequence[Track], frame: FrameInfo) -> None:
        """Update who is inside each zone for this frame."""
        self._tick += 1
        self._now = frame.timestamp
        anchors = {
            t.track_id: (t, normalize(t.bbox.bottom_center, frame.width, frame.height))
            for t in tracks
        }
        for zone_id, zone in self._zones.items():
            for track_id, (track, anchor) in anchors.items():
                visit = zone.inside.get(track_id)
                if point_in_polygon(anchor, zone.polygon):
                    if visit is None:
                        self._enter(zone_id, zone, track)
                    else:
                        visit.last_seen_at, visit.last_seen_tick = self._now, self._tick
                elif visit is not None:
                    self._exit(zone_id, zone, track_id, visit, at=self._now)
            # Tracks that vanished while inside: close the visit when last seen.
            for track_id, visit in list(zone.inside.items()):
                if self._tick - visit.last_seen_tick > self._forget_after:
                    self._exit(zone_id, zone, track_id, visit, at=visit.last_seen_at)

    def _enter(self, zone_id: str, zone: _ZoneState, track: Track) -> None:
        zone.inside[track.track_id] = _Visit(track.class_name, self._now, self._now, self._tick)
        self._publisher.publish(
            ZoneEntered(
                track_id=track.track_id,
                class_name=track.class_name,
                zone_id=zone_id,
                timestamp=self._now,
            )
        )

    def _exit(
        self, zone_id: str, zone: _ZoneState, track_id: int, visit: _Visit, *, at: float
    ) -> None:
        del zone.inside[track_id]
        dwell = max(0.0, at - visit.entered_at)
        zone.visits += 1
        zone.total_dwell += dwell
        zone.longest_dwell = max(zone.longest_dwell, dwell)
        self._publisher.publish(
            ZoneExited(
                track_id=track_id,
                class_name=visit.class_name,
                zone_id=zone_id,
                timestamp=at,
                dwell_seconds=round(dwell, 2),
            )
        )
        logger.info(
            "zone_exited", zone_id=zone_id, track_id=track_id, dwell_seconds=round(dwell, 2)
        )

    def stats(self) -> Mapping[str, int | float]:
        """Per zone: ``<id>.inside``, ``.visits``, ``.avg_dwell_s`` and ``.max_dwell_s``."""
        result: dict[str, int | float] = {}
        for zone_id, zone in self._zones.items():
            result[f"{zone_id}.inside"] = len(zone.inside)
            result[f"{zone_id}.visits"] = zone.visits
            result[f"{zone_id}.avg_dwell_s"] = (
                round(zone.total_dwell / zone.visits, 2) if zone.visits else 0.0
            )
            result[f"{zone_id}.max_dwell_s"] = round(zone.longest_dwell, 2)
        return result

    def zone_overlays(self) -> Sequence[ZoneOverlay]:
        """Geometry and live dwell for the renderer."""
        return [
            ZoneOverlay(
                zone_id=zone_id,
                polygon=zone.polygon,
                inside=len(zone.inside),
                dwell_by_track={
                    tid: max(0.0, self._now - v.entered_at) for tid, v in zone.inside.items()
                },
            )
            for zone_id, zone in self._zones.items()
        ]

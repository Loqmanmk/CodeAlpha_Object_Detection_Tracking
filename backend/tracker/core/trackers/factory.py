"""TrackerFactory: looks trackers up by their YAML name.

To add a tracker: write a class matching the ``Tracker`` protocol, a
``(TrackerConfig, device) -> Tracker`` builder, and register it below.
"""

from collections.abc import Callable

from tracker.config import TrackerConfig
from tracker.core.interfaces import Tracker
from tracker.core.registry import Registry
from tracker.core.trackers.bytetrack import ByteTrackTracker
from tracker.core.trackers.deepsort import DeepSortTracker
from tracker.core.trackers.embedder import MobileNetEmbedder
from tracker.core.trackers.sort import SortTracker

type TrackerBuilder = Callable[[TrackerConfig, str], Tracker]


def build_deepsort(config: TrackerConfig, device: str) -> DeepSortTracker:
    """Registry builder for Deep SORT with the MobileNetV2 embedder."""
    embedder = MobileNetEmbedder(device=device, half=config.deepsort.half_precision)
    return DeepSortTracker(config.deepsort, embedder)


def build_sort(config: TrackerConfig, device: str) -> SortTracker:
    """Registry builder for SORT (CPU-only maths, ``device`` unused)."""
    return SortTracker(config.sort)


def build_bytetrack(config: TrackerConfig, device: str) -> ByteTrackTracker:
    """Registry builder for ByteTrack (CPU-only maths, ``device`` unused)."""
    return ByteTrackTracker(config.bytetrack)


class TrackerFactory:
    """Factory + Registry for tracking strategies."""

    registry: Registry[TrackerBuilder] = Registry("tracker")

    @classmethod
    def create(cls, config: TrackerConfig, device: str) -> Tracker:
        """Build the tracker named in ``config``."""
        return cls.registry.get(config.name)(config, device)


TrackerFactory.registry.register("deepsort", build_deepsort)
TrackerFactory.registry.register("sort", build_sort)
TrackerFactory.registry.register("bytetrack", build_bytetrack)

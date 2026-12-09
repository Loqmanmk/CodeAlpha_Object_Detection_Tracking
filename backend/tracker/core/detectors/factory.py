"""DetectorFactory: looks detectors up by their YAML name.

To add a detector: write a class matching the ``Detector`` protocol, a
``(DetectorConfig, models_dir) -> Detector`` builder, and register it below.
"""

from collections.abc import Callable
from pathlib import Path

from tracker.config import DetectorConfig
from tracker.core.detectors.yolo import build_yolo_detector
from tracker.core.interfaces import Detector
from tracker.core.registry import Registry

type DetectorBuilder = Callable[[DetectorConfig, Path], Detector]


class DetectorFactory:
    """Factory + Registry for detection strategies."""

    registry: Registry[DetectorBuilder] = Registry("detector")

    @classmethod
    def create(cls, config: DetectorConfig, models_dir: Path) -> Detector:
        """Build the detector named in ``config``."""
        return cls.registry.get(config.name)(config, models_dir)


DetectorFactory.registry.register("yolo", build_yolo_detector)

"""AnalyzerFactory: builds every enabled analyzer from config.

To add an analyzer: write a class matching the ``Analyzer`` protocol, a
builder ``(AnalyzersConfig, EventPublisher, forget_after) -> Analyzer | None``
(``None`` when disabled in config), and register it below.
"""

from collections.abc import Callable

from tracker.config import AnalyzersConfig
from tracker.core.analyzers.line_counter import LineCounter
from tracker.core.analyzers.zone_dwell import ZoneDwell
from tracker.core.interfaces import Analyzer, EventPublisher
from tracker.core.registry import Registry

type AnalyzerBuilder = Callable[[AnalyzersConfig, EventPublisher, int], Analyzer | None]


def build_line_counter(
    config: AnalyzersConfig, publisher: EventPublisher, forget_after: int
) -> LineCounter | None:
    """Registry builder for the line-crossing counter."""
    if not config.line_counter.enabled:
        return None
    return LineCounter(config.line_counter, publisher, forget_after=forget_after)


def build_zone_dwell(
    config: AnalyzersConfig, publisher: EventPublisher, forget_after: int
) -> ZoneDwell | None:
    """Registry builder for zone dwell time (needs at least one zone)."""
    if not config.zone_dwell.enabled or not config.zone_dwell.zones:
        return None
    return ZoneDwell(config.zone_dwell, publisher, forget_after=forget_after)


class AnalyzerFactory:
    """Factory + Registry for analyzers (several can run at once)."""

    registry: Registry[AnalyzerBuilder] = Registry("analyzer")

    @classmethod
    def create_all(
        cls, config: AnalyzersConfig, publisher: EventPublisher, forget_after: int
    ) -> list[Analyzer]:
        """Build every registered analyzer that is enabled in ``config``."""
        analyzers = []
        for name in cls.registry.names():
            analyzer = cls.registry.get(name)(config, publisher, forget_after)
            if analyzer is not None:
                analyzers.append(analyzer)
        return analyzers


AnalyzerFactory.registry.register("line_counter", build_line_counter)
AnalyzerFactory.registry.register("zone_dwell", build_zone_dwell)

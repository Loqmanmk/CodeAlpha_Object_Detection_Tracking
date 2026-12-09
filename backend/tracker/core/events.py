"""In-process event bus.

Observer: analyzers publish domain events (``LineCrossed``, ``ZoneEntered``...)
without knowing who listens; subscribers (CSV logger, WebSocket broadcaster,
alerts) react without knowing who produced them. Adding a new consumer never
touches an analyzer.
"""

import threading
from collections.abc import Callable

from tracker.core.domain import Event
from tracker.core.interfaces import EventHandler
from tracker.logging_setup import get_logger

logger = get_logger(__name__)


class EventBus:
    """Synchronous, thread-safe publish/subscribe.

    Handlers run on the publisher's thread, in subscription order. A failing
    handler is logged and skipped so one broken subscriber can never stop the
    video pipeline or starve the others.
    """

    def __init__(self) -> None:
        self._subscribers: list[tuple[EventHandler, tuple[type[object], ...]]] = []
        self._lock = threading.Lock()

    def subscribe(self, handler: EventHandler, *event_types: type[object]) -> Callable[[], None]:
        """Call ``handler`` for every event (or only for ``event_types``).

        Returns a function that removes this subscription.
        """
        entry = (handler, event_types)
        with self._lock:
            self._subscribers.append(entry)

        def unsubscribe() -> None:
            with self._lock:
                if entry in self._subscribers:
                    self._subscribers.remove(entry)

        return unsubscribe

    def publish(self, event: Event) -> None:
        """Deliver ``event`` to every matching subscriber."""
        with self._lock:
            subscribers = list(self._subscribers)  # call handlers outside the lock
        for handler, event_types in subscribers:
            if event_types and not isinstance(event, event_types):
                continue
            try:
                handler(event)
            except Exception:
                logger.exception("event_handler_failed", event_type=type(event).__name__)

    @property
    def subscriber_count(self) -> int:
        """Number of active subscriptions (useful for tests and health checks)."""
        with self._lock:
            return len(self._subscribers)

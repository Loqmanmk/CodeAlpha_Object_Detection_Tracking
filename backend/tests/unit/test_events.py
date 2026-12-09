import csv
import threading
from pathlib import Path

import pytest

from tracker.core.domain import Event, LineCrossed, ZoneEntered, ZoneExited
from tracker.core.events import EventBus
from tracker.core.interfaces import EventPublisher, EventSink
from tracker.core.sinks import CsvEventLogger
from tracker.core.sinks.csv_logger import CSV_COLUMNS, event_to_row

CROSSED = LineCrossed(track_id=1, class_name="car", direction="in", timestamp=1.23456)
ENTERED = ZoneEntered(track_id=2, class_name="person", zone_id="door", timestamp=2.0)


class TestEventBus:
    def test_is_a_publisher(self) -> None:
        assert isinstance(EventBus(), EventPublisher)

    def test_delivers_to_every_subscriber_in_order(self) -> None:
        bus, received = EventBus(), list[tuple[str, Event]]()
        bus.subscribe(lambda e: received.append(("a", e)))
        bus.subscribe(lambda e: received.append(("b", e)))

        bus.publish(CROSSED)

        assert received == [("a", CROSSED), ("b", CROSSED)]

    def test_filters_by_event_type(self) -> None:
        bus, received = EventBus(), list[Event]()
        bus.subscribe(received.append, ZoneEntered, ZoneExited)

        bus.publish(CROSSED)
        bus.publish(ENTERED)

        assert received == [ENTERED]

    def test_unsubscribe(self) -> None:
        bus, received = EventBus(), list[Event]()
        unsubscribe = bus.subscribe(received.append)

        unsubscribe()
        unsubscribe()  # idempotent
        bus.publish(CROSSED)

        assert received == []
        assert bus.subscriber_count == 0

    def test_a_failing_handler_does_not_stop_the_others(self) -> None:
        bus, received = EventBus(), list[Event]()

        def broken(event: Event) -> None:
            raise RuntimeError("boom")

        bus.subscribe(broken)
        bus.subscribe(received.append)

        bus.publish(CROSSED)

        assert received == [CROSSED]

    def test_handler_may_unsubscribe_itself_while_publishing(self) -> None:
        bus, received = EventBus(), list[Event]()

        def once(event: Event) -> None:
            received.append(event)
            unsubscribe()

        unsubscribe = bus.subscribe(once)

        bus.publish(CROSSED)
        bus.publish(CROSSED)

        assert len(received) == 1

    def test_concurrent_publishers(self) -> None:
        bus, received = EventBus(), list[Event]()
        lock = threading.Lock()

        def handler(event: Event) -> None:
            with lock:
                received.append(event)

        bus.subscribe(handler)

        def publish_many() -> None:
            for _ in range(200):
                bus.publish(CROSSED)

        threads = [threading.Thread(target=publish_many) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert len(received) == 800


class TestCsvEventLogger:
    def _read(self, path: Path) -> list[dict[str, str]]:
        with path.open(encoding="utf-8", newline="") as file:
            return list(csv.DictReader(file))

    def test_is_an_event_sink(self, tmp_path: Path) -> None:
        logger = CsvEventLogger(tmp_path / "e.csv")
        logger.close()

        assert isinstance(logger, EventSink)

    def test_header_is_written_even_without_events(self, tmp_path: Path) -> None:
        path = tmp_path / "nested" / "events.csv"
        CsvEventLogger(path).close()

        assert path.read_text(encoding="utf-8").strip() == ",".join(CSV_COLUMNS)

    def test_writes_one_row_per_event(self, tmp_path: Path) -> None:
        path = tmp_path / "events.csv"
        logger = CsvEventLogger(path)
        logger.handle(CROSSED)
        logger.handle(ZoneExited(3, "person", "door", timestamp=9.0, dwell_seconds=4.5))
        logger.close()

        rows = self._read(path)
        assert logger.rows_written == 2
        assert rows[0] == {
            "timestamp": "1.235",
            "event": "line_crossed",
            "track_id": "1",
            "class_name": "car",
            "direction": "in",
            "line_id": "default",
            "zone_id": "",
            "dwell_seconds": "",
        }
        assert rows[1]["event"] == "zone_exited"
        assert rows[1]["dwell_seconds"] == "4.5"

    def test_rows_are_flushed_immediately(self, tmp_path: Path) -> None:
        path = tmp_path / "events.csv"
        logger = CsvEventLogger(path)
        logger.handle(CROSSED)

        assert len(self._read(path)) == 1
        logger.close()

    def test_close_is_idempotent_and_later_events_are_ignored(self, tmp_path: Path) -> None:
        logger = CsvEventLogger(tmp_path / "events.csv")
        logger.close()
        logger.close()
        logger.handle(CROSSED)

        assert logger.rows_written == 0

    def test_subscribed_to_a_bus(self, tmp_path: Path) -> None:
        bus, logger = EventBus(), CsvEventLogger(tmp_path / "events.csv")
        bus.subscribe(logger.handle)

        bus.publish(CROSSED)
        bus.publish(ENTERED)
        logger.close()

        assert [r["event"] for r in self._read(logger.path)] == ["line_crossed", "zone_entered"]


@pytest.mark.parametrize("payload", ["=1+1", "+cmd", "-2", "@SUM(A1)"])
def test_formula_injection_is_neutralised(payload: str) -> None:
    row = event_to_row(ZoneEntered(1, payload, "door", 0.0))

    assert row["class_name"] == "'" + payload

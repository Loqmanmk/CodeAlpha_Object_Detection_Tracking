"""Event subscriber that appends every event to a CSV file."""

import csv
import dataclasses
import threading
from pathlib import Path
from typing import IO

from tracker.core.domain import Event, LineCrossed, ZoneEntered, ZoneExited
from tracker.logging_setup import get_logger

logger = get_logger(__name__)

CSV_COLUMNS = (
    "timestamp",
    "event",
    "track_id",
    "class_name",
    "direction",
    "line_id",
    "zone_id",
    "dwell_seconds",
)

_EVENT_NAMES: dict[type[object], str] = {
    LineCrossed: "line_crossed",
    ZoneEntered: "zone_entered",
    ZoneExited: "zone_exited",
}

# Cells starting with these are evaluated as formulas by spreadsheet apps.
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _safe_cell(value: object) -> object:
    """Neutralise CSV/formula injection (OWASP) in text cells."""
    if isinstance(value, str) and value.startswith(_FORMULA_PREFIXES):
        return "'" + value
    return value


def event_to_row(event: Event) -> dict[str, object]:
    """Flatten an event into one CSV row (missing columns stay empty)."""
    row: dict[str, object] = dict.fromkeys(CSV_COLUMNS, "")
    row.update(dataclasses.asdict(event))
    row["event"] = _EVENT_NAMES[type(event)]
    if isinstance(row["timestamp"], float):
        row["timestamp"] = round(row["timestamp"], 3)
    return {key: _safe_cell(row[key]) for key in CSV_COLUMNS}


class CsvEventLogger:
    """Writes one row per event; the file is created with its header right away.

    Each row is flushed immediately so the file is useful even if the
    process is stopped abruptly.
    """

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._path = path
        self._file: IO[str] | None = path.open("w", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(self._file, fieldnames=CSV_COLUMNS)
        self._writer.writeheader()
        self._rows = 0
        self._lock = threading.Lock()

    @property
    def path(self) -> Path:
        """Where events are written."""
        return self._path

    @property
    def rows_written(self) -> int:
        """Number of events written so far."""
        return self._rows

    def handle(self, event: Event) -> None:
        """Append ``event`` as a row."""
        with self._lock:
            if self._file is None:
                return
            self._writer.writerow(event_to_row(event))
            self._file.flush()
            self._rows += 1

    def close(self) -> None:
        """Close the file. Safe to call more than once."""
        with self._lock:
            if self._file is not None:
                self._file.close()
                self._file = None
                logger.info("events_csv_closed", path=str(self._path), rows=self._rows)

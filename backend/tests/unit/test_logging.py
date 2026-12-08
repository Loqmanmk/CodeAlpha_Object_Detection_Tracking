import json
import logging

import pytest

from tracker.logging_setup import configure_logging, get_logger


def test_json_logs_are_one_object_per_line(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO", json=True)

    get_logger("tracker.test").info("frame_processed", fps=24.5, detections=3)
    logging.getLogger("thirdparty").warning("plain stdlib message")

    lines = [line for line in capsys.readouterr().out.splitlines() if line]
    records = [json.loads(line) for line in lines]

    assert records[0]["event"] == "frame_processed"
    assert records[0]["fps"] == 24.5
    assert records[0]["level"] == "info"
    assert records[0]["logger"] == "tracker.test"
    assert "timestamp" in records[0]
    assert records[1]["event"] == "plain stdlib message"
    assert records[1]["level"] == "warning"


def test_level_filters_lower_messages(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("WARNING", json=True)

    get_logger("tracker.test").info("hidden")

    assert capsys.readouterr().out == ""

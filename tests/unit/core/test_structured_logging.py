import json
import logging
import sys

import pytest

from creatorstudio_core.structured_logging import JsonFormatter, configure_logging


def _record(msg: str = "hello", **extra: object) -> logging.LogRecord:
    record = logging.LogRecord("test.logger", logging.INFO, __file__, 1, msg, (), None)
    for key, value in extra.items():
        setattr(record, key, value)
    return record


def test_formats_record_as_json_with_extras() -> None:
    line = JsonFormatter("api").format(_record("job_done", job_id="abc", count=3))
    payload = json.loads(line)
    assert payload["message"] == "job_done"
    assert payload["level"] == "INFO"
    assert payload["service"] == "api"
    assert payload["logger"] == "test.logger"
    assert payload["job_id"] == "abc"
    assert payload["count"] == 3
    assert "timestamp" in payload
    assert "pathname" not in payload  # standard attributes are not leaked


def test_includes_exception_text() -> None:
    try:
        raise ValueError("boom")
    except ValueError:
        record = logging.LogRecord("t", logging.ERROR, __file__, 1, "failed", (), sys.exc_info())
    payload = json.loads(JsonFormatter("worker").format(record))
    assert "ValueError: boom" in payload["exc_info"]


def test_configure_logging_writes_json_to_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("worker", "INFO")
    logging.getLogger("x").info("started", extra={"a": 1})
    logging.getLogger("x").debug("hidden")
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert lines == [lines[0]]
    assert lines[0]["message"] == "started"
    assert lines[0]["a"] == 1
    assert lines[0]["service"] == "worker"

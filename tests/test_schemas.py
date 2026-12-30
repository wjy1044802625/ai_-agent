import pytest
from pydantic import ValidationError

from app.schemas import LogEntry, parse_log

VALID = '{"timestamp": "2026-12-28 10:15:32", "level": "INFO", "service": "order-service", "message": "ok"}'


def test_parse_log_valid():
    entry = parse_log(VALID)
    assert entry.level == "INFO"
    assert entry.error_type is None
    assert entry.user_id is None


def test_parse_log_bad_level_raises_with_detail():
    raw = '{"timestamp": "t", "level": "DEBUG", "service": "s", "message": "m"}'
    with pytest.raises(ValidationError) as exc_info:
        parse_log(raw)
    errors = exc_info.value.errors()
    assert any(err["loc"] == ("level",) and err["type"] == "literal_error" for err in errors)


def test_parse_log_extra_field_forbidden():
    raw = VALID[:-1] + ', "oops": 1}'
    with pytest.raises(ValidationError) as exc_info:
        parse_log(raw)
    assert any(err["type"] == "extra_forbidden" for err in exc_info.value.errors())


def test_parse_log_missing_required_field():
    raw = '{"level": "WARN", "service": "s", "message": "m"}'
    with pytest.raises(ValidationError) as exc_info:
        parse_log(raw)
    assert any(err["type"] == "missing" and err["loc"] == ("timestamp",) for err in exc_info.value.errors())


def test_parse_log_markdown_fence_fails_today():
    raw = "```json\n" + VALID + "\n```"
    with pytest.raises(ValidationError):
        parse_log(raw)

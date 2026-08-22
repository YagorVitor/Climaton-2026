import json
import logging

from app.core.logging import JsonFormatter, configure_logging, request_id_context


def test_json_formatter_emits_structured_request_context() -> None:
    formatter = JsonFormatter()
    token = request_id_context.set("request-123")
    try:
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="completed",
            args=(),
            exc_info=None,
        )
        record.status_code = 200

        payload = json.loads(formatter.format(record))
    finally:
        request_id_context.reset(token)

    assert payload["message"] == "completed"
    assert payload["level"] == "INFO"
    assert payload["request_id"] == "request-123"
    assert payload["status_code"] == 200


def test_configure_logging_suppresses_external_request_urls_at_info() -> None:
    configure_logging("INFO")

    assert logging.getLogger("httpx").getEffectiveLevel() == logging.WARNING
    assert logging.getLogger("httpcore").getEffectiveLevel() == logging.WARNING

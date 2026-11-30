import logging

from app.core.logging import HANDLER_NAME, configure_logging, format_event, log_event


def test_format_event_sorts_keys():
    assert format_event("email.send", outcome="sent", a=1) == "email.send a=1 outcome=sent"


def test_values_with_spaces_or_newlines_stay_on_one_line():
    line = format_event("x", reason="two words", detail="a\nb")
    assert "\n" not in line
    assert line == "x detail='a\\nb' reason='two words'"


def test_log_event_writes_one_line_at_the_given_level(caplog):
    caplog.set_level(logging.INFO)
    logger = logging.getLogger("test.events")
    log_event(logger, "email.send", level=logging.WARNING, outcome="failed", user_id=7)
    record = caplog.records[-1]
    assert record.levelno == logging.WARNING
    assert record.getMessage() == "email.send outcome=failed user_id=7"


def test_configure_logging_twice_adds_one_handler():
    root = logging.getLogger()
    before = root.level
    try:
        configure_logging("INFO")
        configure_logging("INFO")
        ours = [h for h in root.handlers if h.name == HANDLER_NAME]
        assert len(ours) == 1
        assert root.level == logging.INFO
    finally:
        for handler in [h for h in root.handlers if h.name == HANDLER_NAME]:
            root.removeHandler(handler)
        root.setLevel(before)

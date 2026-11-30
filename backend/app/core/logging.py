"""Stdout logging for the backend.

Vercel runtime logs and `kiri logs balance-api` both read stdout, so one
handler on the root logger is enough. Events are one line each:
`<time> <LEVEL> <logger> <event> key=value ...`.

Privacy rule: log the user id, never email addresses, names, passwords,
tokens, token hashes, links, provider response bodies, or API keys.
"""

import logging
import sys
from typing import Any

HANDLER_NAME = "balance-stdout"
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"


def configure_logging(level: str) -> None:
    root = logging.getLogger()
    root.setLevel(level.upper())
    if any(handler.name == HANDLER_NAME for handler in root.handlers):
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.name = HANDLER_NAME
    handler.setFormatter(logging.Formatter(LOG_FORMAT))
    root.addHandler(handler)


def _format_value(value: Any) -> str:
    text = str(value)
    # Only whitespace and quotes need quoting: a reader splits each field on its first "=".
    if text == "" or any(ch in text for ch in (" ", '"', "'", "\n", "\r", "\t")):
        return repr(text)
    return text


def format_event(event: str, **fields: Any) -> str:
    parts = [event] + [f"{key}={_format_value(fields[key])}" for key in sorted(fields)]
    return " ".join(parts)


def log_event(logger: logging.Logger, event: str, level: int = logging.INFO, **fields: Any) -> None:
    """Write `event key=value ...` on one line, keys sorted."""
    logger.log(level, format_event(event, **fields))

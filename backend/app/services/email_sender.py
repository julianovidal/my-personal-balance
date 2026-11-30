"""Send email through Resend, or log the link in local runs.

`EMAIL_BACKEND=resend` posts to Resend's REST API with httpx2.
`EMAIL_BACKEND=console` (the default) logs only the link; it must never run in production.
"""

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

import httpx2

from app.core.logging import log_event

if TYPE_CHECKING:
    from app.core.config import Settings

logger = logging.getLogger(__name__)

RESEND_EMAILS_URL = "https://api.resend.com/emails"
SEND_TIMEOUT_SECONDS = 10.0


class EmailSendError(Exception):
    """The provider did not accept the email. `reason` is timeout, connection, or http_<status>."""

    def __init__(self, reason: str, name: str | None = None):
        super().__init__(reason)
        self.reason = reason
        self.name = name


class EmailSender(Protocol):
    def send(self, to: str, subject: str, text: str, html: str, link: str) -> str | None:
        """Send one email and return the provider's message id, if any."""
        ...


@dataclass
class ResendEmailSender:
    api_key: str
    from_address: str
    client: httpx2.Client | None = None

    def send(self, to: str, subject: str, text: str, html: str, link: str) -> str | None:
        # `link` is already inside text and html; only the console sender uses it.
        payload = {"from": self.from_address, "to": [to], "subject": subject, "text": text, "html": html}
        headers = {"Authorization": f"Bearer {self.api_key}"}
        client = self.client or httpx2.Client(timeout=httpx2.Timeout(SEND_TIMEOUT_SECONDS))
        try:
            response = client.post(RESEND_EMAILS_URL, json=payload, headers=headers)
        except httpx2.TimeoutException as exc:
            raise EmailSendError("timeout") from exc
        except httpx2.HTTPError as exc:
            raise EmailSendError("connection") from exc
        finally:
            if self.client is None:
                client.close()

        body = _json_or_none(response)
        if not 200 <= response.status_code < 300:
            # Log the status and Resend's error name only: the body can echo the recipient.
            name = body.get("name") if isinstance(body, dict) else None
            raise EmailSendError(f"http_{response.status_code}", name=name)
        message_id = body.get("id") if isinstance(body, dict) else None
        return message_id if isinstance(message_id, str) else None


class ConsoleEmailSender:
    """Logs `email.console link=<url>` and nothing else. Local runs and tests only."""

    def send(self, to: str, subject: str, text: str, html: str, link: str) -> str | None:
        log_event(logger, "email.console", link=link)
        return None


def _json_or_none(response: httpx2.Response) -> object:
    try:
        return response.json()
    except ValueError:
        return None


def build_email_sender(settings: "Settings") -> EmailSender:
    if settings.email_backend == "resend":
        return ResendEmailSender(api_key=settings.resend_api_key, from_address=settings.email_from)
    return ConsoleEmailSender()

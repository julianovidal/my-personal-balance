"""Email senders against a mock transport. No database."""

import json
import logging

import httpx2
import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.services.email_sender import (
    RESEND_EMAILS_URL,
    ConsoleEmailSender,
    EmailSendError,
    ResendEmailSender,
    build_email_sender,
)

LINK = "http://localhost:5173/confirm-email#token=abc"


def sender_with(handler) -> ResendEmailSender:
    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    return ResendEmailSender(api_key="re_test", from_address="Balance <onboarding@resend.dev>", client=client)


def send(sender) -> str | None:
    return sender.send("ana@example.com", "Confirm", "Hi Ana " + LINK, "<p>Hi Ana</p>", LINK)


def test_resend_request_and_message_id():
    seen = {}

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["Authorization"]
        seen["body"] = json.loads(request.content)
        return httpx2.Response(200, json={"id": "msg_123"})

    assert send(sender_with(handler)) == "msg_123"
    assert seen["url"] == RESEND_EMAILS_URL
    assert seen["auth"] == "Bearer re_test"
    assert seen["body"] == {
        "from": "Balance <onboarding@resend.dev>",
        "to": ["ana@example.com"],
        "subject": "Confirm",
        "text": "Hi Ana " + LINK,
        "html": "<p>Hi Ana</p>",
    }


@pytest.mark.parametrize("status", [403, 422, 500])
def test_non_2xx_raises_with_status_and_name(status):
    handler = lambda request: httpx2.Response(status, json={"name": "validation_error", "message": "x"})
    with pytest.raises(EmailSendError) as info:
        send(sender_with(handler))
    assert info.value.reason == f"http_{status}"
    assert info.value.name == "validation_error"


def test_error_body_that_is_not_json_has_no_name():
    with pytest.raises(EmailSendError) as info:
        send(sender_with(lambda request: httpx2.Response(502, text="Bad gateway")))
    assert info.value.reason == "http_502"
    assert info.value.name is None


def test_2xx_without_an_id_returns_none():
    assert send(sender_with(lambda request: httpx2.Response(200, text="ok"))) is None
    assert send(sender_with(lambda request: httpx2.Response(200, json={}))) is None


def test_timeout_raises_timeout():
    def handler(request):
        raise httpx2.ReadTimeout("slow", request=request)

    with pytest.raises(EmailSendError) as info:
        send(sender_with(handler))
    assert info.value.reason == "timeout"


def test_connection_error_raises_connection():
    def handler(request):
        raise httpx2.ConnectError("down", request=request)

    with pytest.raises(EmailSendError) as info:
        send(sender_with(handler))
    assert info.value.reason == "connection"


def test_console_sender_logs_only_the_link(caplog):
    caplog.set_level(logging.INFO)
    assert send(ConsoleEmailSender()) is None
    text = caplog.text
    assert f"email.console link={LINK}" in text
    assert "ana@example.com" not in text
    assert "Ana" not in text


def test_build_email_sender_picks_the_backend():
    assert isinstance(build_email_sender(Settings(email_backend="console")), ConsoleEmailSender)
    sender = build_email_sender(Settings(email_backend="resend", resend_api_key="re_x", email_from="a@b.co"))
    assert isinstance(sender, ResendEmailSender)
    assert sender.from_address == "a@b.co"


def test_resend_without_a_key_is_rejected():
    with pytest.raises(ValidationError):
        Settings(email_backend="resend", resend_api_key="")


def test_frontend_base_url_loses_its_trailing_slash():
    assert Settings(frontend_base_url="https://app.example.com/").frontend_base_url == "https://app.example.com"

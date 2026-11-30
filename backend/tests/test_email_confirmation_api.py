"""Email confirmation through the API, against Postgres, with a fake clock and sender."""

from datetime import timedelta

from app.core.config import settings
from app.models.user import USER_STATUS_ACTIVE, USER_STATUS_PENDING, User
from app.services.email_sender import EmailSendError
from tests.auth_helpers import activate, login, register

PASSWORD = "s3cret-pass"


def resend(client, password: str = PASSWORD, email: str = "ana@example.com"):
    return client.post("/api/auth/resend-confirmation", json={"email": email, "password": password})


def confirm(client, token: str):
    return client.post("/api/auth/confirm-email", json={"token": token})


def token_of(fake_sender, index: int = -1) -> str:
    return fake_sender.messages[index].link.split("#token=", 1)[1]


def z(value) -> str:
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


# Register


def test_register_creates_a_pending_user_and_sends_one_email(client, db, fake_sender):
    response = register(client, PASSWORD)

    assert response.status_code == 201
    assert response.json()["status"] == "PENDING"
    assert response.json()["email_sent"] is True
    assert db.query(User).one().status == USER_STATUS_PENDING
    assert [m.to for m in fake_sender.messages] == ["ana@example.com"]


def test_register_with_a_failing_sender_still_creates_the_user(client, db, fake_sender):
    fake_sender.fail = EmailSendError("http_403", name="validation_error")

    response = register(client, PASSWORD)

    assert response.status_code == 201
    assert response.json()["email_sent"] is False
    assert db.query(User).one().status == USER_STATUS_PENDING


def test_duplicate_email_is_400_and_sends_nothing(client, db, fake_sender):
    register(client, PASSWORD, email="pending@example.com")
    register(client, PASSWORD, email="active@example.com")
    activate(db, "active@example.com")
    sent_before = len(fake_sender.messages)

    for email in ("pending@example.com", "active@example.com"):
        response = register(client, PASSWORD, email=email)
        assert response.status_code == 400
        assert response.json() == {"detail": "Email already registered"}
    assert len(fake_sender.messages) == sent_before


# Login


def test_pending_login_with_wrong_password_is_401(client):
    register(client, PASSWORD)
    response = login(client, "wrong")
    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid credentials"}


def test_pending_login_with_right_password_is_403_with_times(client, clock):
    sent_at = clock()
    register(client, PASSWORD)

    response = login(client, PASSWORD)

    assert response.status_code == 403
    assert response.json() == {
        "detail": {
            "code": "EMAIL_NOT_CONFIRMED",
            "last_sent_at": z(sent_at),
            "resend_available_at": z(sent_at + timedelta(minutes=20)),
        }
    }


def test_pending_login_with_no_email_sent_has_null_times(client, fake_sender):
    fake_sender.fail = EmailSendError("timeout")
    register(client, PASSWORD)

    response = login(client, PASSWORD)

    assert response.status_code == 403
    assert response.json()["detail"] == {
        "code": "EMAIL_NOT_CONFIRMED",
        "last_sent_at": None,
        "resend_available_at": None,
    }


# Resend


def test_resend_with_wrong_password_is_401(client):
    register(client, PASSWORD)
    assert resend(client, "wrong").status_code == 401


def test_resend_inside_the_cooldown_is_429(client, clock):
    sent_at = clock()
    register(client, PASSWORD)
    clock.advance(timedelta(minutes=5))

    response = resend(client)

    assert response.status_code == 429
    assert response.json() == {
        "detail": {
            "code": "RESEND_COOLDOWN",
            "last_sent_at": z(sent_at),
            "resend_available_at": z(sent_at + timedelta(minutes=20)),
        }
    }


def test_resend_after_the_user_cap_is_429_daily_limit(client, clock):
    window_start = clock()
    register(client, PASSWORD)
    for _ in range(4):
        clock.advance(timedelta(minutes=20))
        assert resend(client).status_code == 200
    clock.advance(timedelta(minutes=20))

    response = resend(client)

    assert response.status_code == 429
    assert response.json() == {
        "detail": {"code": "RESEND_DAILY_LIMIT", "resend_available_at": z(window_start + timedelta(hours=24))}
    }


def test_resend_success_returns_the_send_time(client, clock, fake_sender):
    register(client, PASSWORD)
    clock.advance(timedelta(minutes=20))

    response = resend(client)

    assert response.status_code == 200
    assert response.json() == {"status": "sent", "last_sent_at": z(clock())}
    assert len(fake_sender.messages) == 2


def test_resend_for_an_active_user_sends_nothing(client, db, fake_sender):
    register(client, PASSWORD)
    activate(db)
    sent_before = len(fake_sender.messages)

    response = resend(client)

    assert response.status_code == 200
    assert response.json() == {"status": "already_confirmed", "last_sent_at": None}
    assert len(fake_sender.messages) == sent_before


def test_resend_with_a_failing_sender_is_503(client, clock, fake_sender):
    register(client, PASSWORD)
    clock.advance(timedelta(minutes=20))
    fake_sender.fail = EmailSendError("http_500")

    response = resend(client)

    assert response.status_code == 503
    assert response.json() == {"detail": {"code": "EMAIL_SEND_FAILED"}}


# Confirm


def test_confirm_then_already_confirmed_then_login(client, fake_sender):
    register(client, PASSWORD)
    token = token_of(fake_sender)

    assert confirm(client, token).json() == {"status": "confirmed"}
    assert confirm(client, token).json() == {"status": "already_confirmed"}
    assert login(client, PASSWORD).status_code == 200


def test_bad_tokens_are_400_token_invalid_never_422(client, clock, fake_sender):
    register(client, PASSWORD)
    replaced = token_of(fake_sender)
    clock.advance(timedelta(minutes=20))
    resend(client)
    current = token_of(fake_sender)

    for token in ("not-a-token", "a" * 200, "", replaced):
        response = confirm(client, token)
        assert response.status_code == 400, token
        assert response.json() == {"detail": {"code": "TOKEN_INVALID"}}

    clock.advance(timedelta(hours=24))
    expired = confirm(client, current)
    assert expired.status_code == 400
    assert expired.json() == {"detail": {"code": "TOKEN_INVALID"}}


# EMAIL_CONFIRMATION_REQUIRED off


def test_switch_off_creates_active_users_and_lets_pending_users_log_in(client, db, fake_sender, monkeypatch):
    register(client, PASSWORD, email="pending@example.com")
    monkeypatch.setattr(settings, "email_confirmation_required", False)
    sent_before = len(fake_sender.messages)

    response = register(client, PASSWORD, email="new@example.com")

    assert response.status_code == 201
    assert response.json()["status"] == "ACTIVE"
    assert response.json()["email_sent"] is False
    assert len(fake_sender.messages) == sent_before
    assert db.query(User).filter_by(email="new@example.com").one().status == USER_STATUS_ACTIVE
    assert login(client, PASSWORD, email="pending@example.com").status_code == 200
    assert resend(client, email="pending@example.com").json()["status"] == "already_confirmed"

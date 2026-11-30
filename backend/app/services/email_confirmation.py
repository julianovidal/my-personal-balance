"""Email confirmation: tokens, sending limits, and confirming (specs/email-confirmation-on-registration.md).

A send holds a row lock on the user's `user_tokens` row while it calls the
provider, so two requests for the same user can't both send. A failed send
rolls back: the row is unchanged, no cooldown starts, and the earlier link
keeps working.
"""

import hashlib
import html
import logging
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.logging import log_event
from app.models.user import USER_STATUS_ACTIVE, USER_STATUS_PENDING, User
from app.models.user_token import PURPOSE_EMAIL_CONFIRMATION, UserToken
from app.services.email_sender import EmailSender, EmailSendError

logger = logging.getLogger(__name__)

TOKEN_TTL = timedelta(hours=24)
RESEND_COOLDOWN = timedelta(minutes=20)
MAX_SENDS_PER_WINDOW = 5
SEND_WINDOW = timedelta(hours=24)
MAX_TOKEN_LENGTH = 128

EMAIL_SUBJECT = "Confirm your email for Balance"


@dataclass(frozen=True)
class Sent:
    last_sent_at: datetime


@dataclass(frozen=True)
class Cooldown:
    last_sent_at: datetime
    available_at: datetime


@dataclass(frozen=True)
class UserCap:
    available_at: datetime


@dataclass(frozen=True)
class SendFailed:
    reason: str  # daily_cap, provider_error, or no_token_row


@dataclass(frozen=True)
class Confirmed:
    pass


@dataclass(frozen=True)
class AlreadyConfirmed:
    pass


@dataclass(frozen=True)
class Invalid:
    pass


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def to_utc_z(value: datetime | None) -> str | None:
    """ISO 8601 in UTC with a Z suffix. Every datetime that leaves the API goes through this."""
    if value is None:
        return None
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_confirmation_email(name: str, link: str) -> tuple[str, str, str]:
    text = (
        f"Hi {name},\n\n"
        f"Confirm your email address for Balance by opening this link:\n\n{link}\n\n"
        "This link expires in 24 hours.\n\n"
        "If you didn't create an account, ignore this email.\n"
    )
    safe_name = html.escape(name)
    safe_link = html.escape(link, quote=True)
    body = (
        f"<p>Hi {safe_name},</p>"
        f'<p>Confirm your email address for Balance by opening this link:</p>'
        f'<p><a href="{safe_link}">Confirm my email</a></p>'
        "<p>This link expires in 24 hours.</p>"
        "<p>If you didn't create an account, ignore this email.</p>"
    )
    return EMAIL_SUBJECT, text, body


def create_pending_user(db: Session, name: str, email: str, password_hash: str) -> User:
    """Insert a PENDING user and its empty confirmation-token row in one commit."""
    user = User(name=name, email=email, password=password_hash, status=USER_STATUS_PENDING)
    user.tokens.append(UserToken(purpose=PURPOSE_EMAIL_CONFIRMATION))
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _window_open(row: UserToken, now: datetime) -> bool:
    return row.send_window_started_at is not None and row.send_window_started_at > now - SEND_WINDOW


def _at_user_cap(row: UserToken, now: datetime) -> bool:
    return _window_open(row, now) and row.send_count >= MAX_SENDS_PER_WINDOW


def _resend_available_at(row: UserToken, now: datetime) -> datetime | None:
    if row.last_sent_at is None:
        return None
    available = row.last_sent_at + RESEND_COOLDOWN
    if _at_user_cap(row, now):
        available = max(available, row.send_window_started_at + SEND_WINDOW)
    return available


def _token_row(db: Session, user_id: int, *, lock: bool) -> UserToken | None:
    query = select(UserToken).where(
        UserToken.user_id == user_id, UserToken.purpose == PURPOSE_EMAIL_CONFIRMATION
    )
    if lock:
        query = query.with_for_update()
    return db.scalar(query)


def _sent_in_last_day(db: Session, now: datetime) -> int:
    total = db.scalar(
        select(func.coalesce(func.sum(UserToken.send_count), 0)).where(
            UserToken.purpose == PURPOSE_EMAIL_CONFIRMATION,
            UserToken.send_window_started_at > now - SEND_WINDOW,
        )
    )
    return int(total or 0)


def send_confirmation(
    db: Session,
    user: User,
    sender: EmailSender,
    now: datetime,
    daily_limit: int,
    frontend_base_url: str,
) -> Sent | Cooldown | UserCap | SendFailed:
    # Read these first: a rollback below expires the loaded user.
    user_id, user_name, user_email = user.id, user.name, user.email

    row = _token_row(db, user_id, lock=True)  # a second request for this user waits here
    if row is None:
        db.rollback()
        log_event(logger, "email.send", logging.WARNING, outcome="failed", reason="no_token_row", user_id=user_id)
        return SendFailed("no_token_row")

    if row.last_sent_at is not None and row.last_sent_at > now - RESEND_COOLDOWN:
        result = Cooldown(last_sent_at=row.last_sent_at, available_at=_resend_available_at(row, now))
        db.rollback()
        log_event(logger, "email.resend_refused", reason="cooldown", user_id=user_id)
        return result

    if _at_user_cap(row, now):
        result = UserCap(available_at=_resend_available_at(row, now))
        db.rollback()
        log_event(logger, "email.resend_refused", reason="user_cap", user_id=user_id)
        return result

    if _sent_in_last_day(db, now) >= daily_limit:
        db.rollback()
        log_event(logger, "email.send", logging.WARNING, outcome="daily_cap", user_id=user_id)
        return SendFailed("daily_cap")

    raw = new_token()
    link = f"{frontend_base_url}/confirm-email#token={raw}"
    subject, text, body = build_confirmation_email(user_name, link)
    try:
        message_id = sender.send(user_email, subject, text, body, link)
    except EmailSendError as exc:
        db.rollback()
        log_event(
            logger,
            "email.send",
            logging.WARNING,
            outcome="failed",
            reason="provider_error",
            provider_reason=exc.reason,
            provider_error=exc.name,
            user_id=user_id,
        )
        return SendFailed("provider_error")

    window_open = _window_open(row, now)
    row.token_hash = hash_token(raw)
    row.expires_at = now + TOKEN_TTL
    row.used_at = None
    row.last_sent_at = now
    row.send_count = row.send_count + 1 if window_open else 1
    if not window_open:
        row.send_window_started_at = now
    db.commit()
    log_event(
        logger, "email.send", outcome="sent", purpose=PURPOSE_EMAIL_CONFIRMATION, message_id=message_id, user_id=user_id
    )
    return Sent(last_sent_at=now)


def confirm(db: Session, raw_token: str, now: datetime) -> Confirmed | AlreadyConfirmed | Invalid:
    if not raw_token or len(raw_token) > MAX_TOKEN_LENGTH:
        log_event(logger, "email.confirm", outcome="invalid")
        return Invalid()

    row = db.scalar(select(UserToken).where(UserToken.token_hash == hash_token(raw_token)).with_for_update())
    if row is None:
        db.rollback()
        log_event(logger, "email.confirm", outcome="invalid")
        return Invalid()

    user_id = row.user_id
    user = db.get(User, user_id)
    if row.used_at is not None:
        already = user is not None and user.status == USER_STATUS_ACTIVE
        db.rollback()
        log_event(logger, "email.confirm", outcome="already_confirmed" if already else "invalid", user_id=user_id)
        return AlreadyConfirmed() if already else Invalid()

    if row.expires_at is None or row.expires_at <= now or user is None:
        db.rollback()
        log_event(logger, "email.confirm", outcome="invalid", user_id=user_id)
        return Invalid()

    row.used_at = now
    user.status = USER_STATUS_ACTIVE
    db.commit()
    log_event(logger, "email.confirm", outcome="confirmed", user_id=user_id)
    return Confirmed()


def confirmation_status(db: Session, user: User, now: datetime) -> tuple[datetime | None, datetime | None]:
    """(last_sent_at, resend_available_at) for the login refusal. Both are None when nothing was sent."""
    row = _token_row(db, user.id, lock=False)
    if row is None or row.last_sent_at is None:
        return None, None
    return row.last_sent_at, _resend_available_at(row, now)

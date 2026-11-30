import logging
from collections.abc import Callable
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_clock, get_email_sender
from app.core.config import settings
from app.core.database import get_db
from app.core.logging import log_event
from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import USER_STATUS_ACTIVE, USER_STATUS_PENDING, User
from app.schemas.auth import (
    ConfirmEmailRequest,
    ConfirmEmailResponse,
    LoginRequest,
    RegisterRequest,
    RegisterResponse,
    ResendConfirmationRequest,
    ResendConfirmationResponse,
    TokenResponse,
)
from app.services import email_confirmation as confirmation
from app.services.email_sender import EmailSender

logger = logging.getLogger(__name__)

# Every route here sits under /auth/ so the frontend's logout interceptor ignores their 401 and 403.
router = APIRouter(prefix="/auth", tags=["auth"])


def _error(status_code: int, code: str, **fields: Any) -> HTTPException:
    """An HTTPException with an object detail. FastAPI doesn't encode detail, so datetimes become strings here."""
    detail: dict[str, Any] = {"code": code}
    for key, value in fields.items():
        detail[key] = confirmation.to_utc_z(value) if isinstance(value, datetime) or value is None else value
    return HTTPException(status_code=status_code, detail=detail)


def _authenticate(db: Session, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == email.lower()))
    if not user or not verify_password(password, user.password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    return user


@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
    clock: Callable[[], datetime] = Depends(get_clock),
    sender: EmailSender = Depends(get_email_sender),
):
    email = payload.email.lower()
    existing = db.scalar(select(User).where(User.email == email))
    if existing:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already registered")

    if not settings.email_confirmation_required:
        user = User(name=payload.name, email=email, password=hash_password(payload.password), status=USER_STATUS_ACTIVE)
        db.add(user)
        db.commit()
        db.refresh(user)
        return RegisterResponse(id=user.id, name=user.name, email=user.email, status=USER_STATUS_ACTIVE, email_sent=False)

    user = confirmation.create_pending_user(db, payload.name, email, hash_password(payload.password))
    user_id, user_name = user.id, user.name
    result = confirmation.send_confirmation(
        db, user, sender, clock(), settings.email_daily_send_limit, settings.frontend_base_url
    )
    return RegisterResponse(
        id=user_id,
        name=user_name,
        email=email,
        status=USER_STATUS_PENDING,
        email_sent=isinstance(result, confirmation.Sent),
    )


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
    clock: Callable[[], datetime] = Depends(get_clock),
):
    user = _authenticate(db, payload.email, payload.password)
    if settings.email_confirmation_required and user.status == USER_STATUS_PENDING:
        last_sent_at, resend_available_at = confirmation.confirmation_status(db, user, clock())
        log_event(logger, "auth.login_refused", reason="not_confirmed", user_id=user.id)
        raise _error(
            status.HTTP_403_FORBIDDEN,
            "EMAIL_NOT_CONFIRMED",
            last_sent_at=last_sent_at,
            resend_available_at=resend_available_at,
        )

    token = create_access_token(str(user.id))
    return TokenResponse(access_token=token)


@router.post("/resend-confirmation", response_model=ResendConfirmationResponse)
def resend_confirmation(
    payload: ResendConfirmationRequest,
    db: Session = Depends(get_db),
    clock: Callable[[], datetime] = Depends(get_clock),
    sender: EmailSender = Depends(get_email_sender),
):
    user = _authenticate(db, payload.email, payload.password)
    if user.status == USER_STATUS_ACTIVE or not settings.email_confirmation_required:
        return ResendConfirmationResponse(status="already_confirmed")

    result = confirmation.send_confirmation(
        db, user, sender, clock(), settings.email_daily_send_limit, settings.frontend_base_url
    )
    match result:
        case confirmation.Sent(last_sent_at=last_sent_at):
            return ResendConfirmationResponse(status="sent", last_sent_at=last_sent_at)
        case confirmation.Cooldown(last_sent_at=last_sent_at, available_at=available_at):
            raise _error(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "RESEND_COOLDOWN",
                last_sent_at=last_sent_at,
                resend_available_at=available_at,
            )
        case confirmation.UserCap(available_at=available_at):
            raise _error(status.HTTP_429_TOO_MANY_REQUESTS, "RESEND_DAILY_LIMIT", resend_available_at=available_at)
        case _:
            raise _error(status.HTTP_503_SERVICE_UNAVAILABLE, "EMAIL_SEND_FAILED")


@router.post("/confirm-email", response_model=ConfirmEmailResponse)
def confirm_email(
    payload: ConfirmEmailRequest,
    db: Session = Depends(get_db),
    clock: Callable[[], datetime] = Depends(get_clock),
):
    result = confirmation.confirm(db, payload.token, clock())
    if isinstance(result, confirmation.Confirmed):
        return ConfirmEmailResponse(status="confirmed")
    if isinstance(result, confirmation.AlreadyConfirmed):
        return ConfirmEmailResponse(status="already_confirmed")
    raise _error(status.HTTP_400_BAD_REQUEST, "TOKEN_INVALID")

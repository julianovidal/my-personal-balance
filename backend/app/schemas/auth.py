from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, field_serializer, field_validator

from app.core.security import BCRYPT_MAX_PASSWORD_BYTES, password_byte_length
from app.services.email_confirmation import to_utc_z


class RegisterRequest(BaseModel):
    name: str
    email: EmailStr
    password: str

    @field_validator("password")
    @classmethod
    def password_fits_bcrypt(cls, value: str) -> str:
        if password_byte_length(value) > BCRYPT_MAX_PASSWORD_BYTES:
            raise ValueError(f"Password must be at most {BCRYPT_MAX_PASSWORD_BYTES} bytes")
        return value


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class RegisterResponse(BaseModel):
    id: int
    name: str
    email: EmailStr
    status: Literal["PENDING", "ACTIVE"]
    email_sent: bool


class ResendConfirmationRequest(BaseModel):
    email: EmailStr
    password: str


class ResendConfirmationResponse(BaseModel):
    status: Literal["sent", "already_confirmed"]
    last_sent_at: datetime | None = None

    @field_serializer("last_sent_at")
    def serialize_last_sent_at(self, value: datetime | None) -> str | None:
        return to_utc_z(value)


class ConfirmEmailRequest(BaseModel):
    # No length limit here: confirm() rejects bad tokens with 400 TOKEN_INVALID, never 422.
    token: str


class ConfirmEmailResponse(BaseModel):
    status: Literal["confirmed", "already_confirmed"]

from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Balance API"
    secret_key: str = "change-me"
    access_token_expire_minutes: int = 60 * 24
    database_url: str = "postgresql+psycopg://balance:balance@localhost:5432/balance"
    cors_origins: list[str] = ["http://localhost:5173"]
    log_level: str = "INFO"

    # Email confirmation (specs/email-confirmation-on-registration.md)
    email_backend: Literal["console", "resend"] = "console"
    resend_api_key: str = ""
    # Resend's test sender delivers only to the Resend account owner's address.
    email_from: str = "Balance <onboarding@resend.dev>"
    frontend_base_url: str = "http://localhost:5173"
    email_daily_send_limit: int = 80
    email_confirmation_required: bool = True

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    @field_validator("frontend_base_url")
    @classmethod
    def strip_trailing_slash(cls, value: str) -> str:
        return value.rstrip("/")

    @model_validator(mode="after")
    def resend_needs_a_key(self) -> "Settings":
        if self.email_backend == "resend" and not self.resend_api_key:
            raise ValueError("RESEND_API_KEY is required when EMAIL_BACKEND=resend")
        return self


settings = Settings()

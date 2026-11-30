from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

PURPOSE_EMAIL_CONFIRMATION = "email_confirmation"


class UserToken(Base):
    """One row per user and purpose. Each send overwrites token_hash, which cancels the earlier link."""

    __tablename__ = "user_tokens"
    __table_args__ = (
        UniqueConstraint("user_id", "purpose", name="uq_user_tokens_user_purpose"),
        CheckConstraint("purpose IN ('email_confirmation')", name="ck_user_tokens_purpose"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE", name="fk_user_tokens_user_id_users"), nullable=False
    )
    purpose: Mapped[str] = mapped_column(String(32), nullable=False)
    # Hex SHA-256 of the raw token. NULL until the first successful send.
    token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True, index=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    send_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    send_window_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    user: Mapped["User"] = relationship(back_populates="tokens")

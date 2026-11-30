from sqlalchemy import CheckConstraint, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

USER_STATUS_PENDING = "PENDING"
USER_STATUS_ACTIVE = "ACTIVE"


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("status IN ('PENDING', 'ACTIVE')", name="ck_users_status"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password: Mapped[str] = mapped_column(String(255), nullable=False)
    # The Python default applies at INSERT; the server default covers the
    # migration, create_all, and raw SQL. Don't read status on an unflushed User.
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=USER_STATUS_ACTIVE, server_default=USER_STATUS_ACTIVE
    )

    accounts: Mapped[list["Account"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    tags: Mapped[list["Tag"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    tokens: Mapped[list["UserToken"]] = relationship(back_populates="user", cascade="all, delete-orphan")

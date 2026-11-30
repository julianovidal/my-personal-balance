"""Test setup.

API tests use a real Postgres database, `balance_test`, separate from the app's
`balance` database. It is created on first use. Override the URL with
TEST_DATABASE_URL. Tests that only exercise pure functions need no database.
"""

import os
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://balance:balance@localhost:5432/balance_test"
)


def _ensure_database(url: str) -> None:
    target = make_url(url)
    admin = create_engine(target.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.execute(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": target.database}).scalar()
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{target.database}"'))
    admin.dispose()


@pytest.fixture(scope="session")
def engine():
    from app.core.database import Base
    import app.models  # noqa: F401  (registers every table on Base.metadata)

    try:
        _ensure_database(TEST_DATABASE_URL)
    except Exception as exc:  # pragma: no cover - environment dependent
        pytest.skip(f"Postgres test database unavailable: {exc}")
    eng = create_engine(TEST_DATABASE_URL, future=True)
    Base.metadata.drop_all(eng)
    Base.metadata.create_all(eng)
    yield eng
    Base.metadata.drop_all(eng)
    eng.dispose()


@pytest.fixture
def db(engine):
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = Session()
    yield session
    session.close()
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE user_tokens, transactions, account_import_mappings, tags, accounts, users RESTART IDENTITY CASCADE"))


CLOCK_START = datetime(2026, 11, 30, 17, 0, 0, tzinfo=timezone.utc)


class FakeClock:
    """A test clock. Call it for the current time; set() or advance() to move it."""

    def __init__(self, start: datetime = CLOCK_START):
        self.now = start

    def __call__(self) -> datetime:
        return self.now

    def set(self, value: datetime) -> None:
        self.now = value

    def advance(self, delta: timedelta) -> None:
        self.now = self.now + delta


@dataclass
class SentMessage:
    to: str
    subject: str
    text: str
    link: str


@dataclass
class FakeEmailSender:
    """Records messages. `fail` is raised by send when set. `block` is (entered, release):
    send sets `entered`, then waits on `release` (10 s timeout)."""

    messages: list[SentMessage] = field(default_factory=list)
    fail: Exception | None = None
    block: tuple[threading.Event, threading.Event] | None = None

    def send(self, to: str, subject: str, text: str, html: str, link: str) -> str | None:
        if self.block is not None:
            entered, release = self.block
            entered.set()
            release.wait(10)
        if self.fail is not None:
            raise self.fail
        self.messages.append(SentMessage(to=to, subject=subject, text=text, link=link))
        return f"msg_{len(self.messages)}"


@pytest.fixture(autouse=True)
def email_settings(monkeypatch):
    """Pin email settings so a developer's backend/.env never leaks into tests.
    A test that needs another value calls monkeypatch.setattr(settings, "<name>", <value>)."""
    from app.core.config import settings

    monkeypatch.setattr(settings, "email_backend", "console")
    monkeypatch.setattr(settings, "email_confirmation_required", True)
    monkeypatch.setattr(settings, "email_daily_send_limit", 80)
    monkeypatch.setattr(settings, "frontend_base_url", "http://localhost:5173")


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def fake_sender():
    return FakeEmailSender()


@pytest.fixture
def client(db, clock, fake_sender):
    from fastapi.testclient import TestClient

    from app.api.deps import get_clock, get_email_sender
    from app.core.database import get_db
    from app.main import app

    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_clock] = lambda: clock
    app.dependency_overrides[get_email_sender] = lambda: fake_sender
    yield TestClient(app)
    app.dependency_overrides.clear()

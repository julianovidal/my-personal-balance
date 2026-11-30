"""Confirmation service against the test Postgres, with a fake clock and sender."""

import logging
import threading
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.core.security import hash_password
from app.models.user import USER_STATUS_ACTIVE, USER_STATUS_PENDING, User
from app.models.user_token import UserToken
from app.services import email_confirmation as ec
from app.services.email_sender import EmailSendError
from tests.conftest import FakeEmailSender

BASE_URL = "http://localhost:5173"
NAME = "Zelda Quixote"
EMAIL = "zelda@example.com"


def make_user(db) -> User:
    return ec.create_pending_user(db, NAME, EMAIL, hash_password("s3cret-pass"))


def send(db, user, sender, clock, daily_limit=80):
    return ec.send_confirmation(db, user, sender, clock(), daily_limit, BASE_URL)


def token_row(db, user_id) -> UserToken:
    db.expire_all()
    return db.scalar(select(UserToken).where(UserToken.user_id == user_id))


def raw_token(message) -> str:
    return message.link.split("#token=", 1)[1]


def snapshot(row: UserToken) -> tuple:
    return (row.token_hash, row.expires_at, row.used_at, row.last_sent_at, row.send_count, row.send_window_started_at)


# Sending


def test_first_send_stores_only_the_hash(db, clock, fake_sender):
    user = make_user(db)
    result = send(db, user, fake_sender, clock)

    assert result == ec.Sent(last_sent_at=clock())
    message = fake_sender.messages[0]
    assert message.to == EMAIL
    assert message.subject == "Confirm your email for Balance"
    assert message.link.startswith(f"{BASE_URL}/confirm-email#token=")
    assert message.link in message.text
    row = token_row(db, user.id)
    raw = raw_token(message)
    assert row.token_hash == ec.hash_token(raw)
    assert raw not in row.token_hash
    assert row.expires_at == clock() + timedelta(hours=24)
    assert row.send_count == 1
    assert row.send_window_started_at == clock()


def test_cooldown_boundary(db, clock, fake_sender):
    user = make_user(db)
    first = clock()
    send(db, user, fake_sender, clock)

    clock.advance(timedelta(minutes=19, seconds=59))
    assert send(db, user, fake_sender, clock) == ec.Cooldown(
        last_sent_at=first, available_at=first + timedelta(minutes=20)
    )

    clock.set(first + timedelta(minutes=20))
    assert isinstance(send(db, user, fake_sender, clock), ec.Sent)
    assert len(fake_sender.messages) == 2


def test_sixth_send_in_24_hours_hits_the_user_cap_and_the_window_resets(db, clock, fake_sender):
    user = make_user(db)
    window_start = clock()
    for _ in range(5):
        assert isinstance(send(db, user, fake_sender, clock), ec.Sent)
        clock.advance(timedelta(minutes=20))

    assert send(db, user, fake_sender, clock) == ec.UserCap(available_at=window_start + timedelta(hours=24))

    clock.set(window_start + timedelta(hours=24))
    assert isinstance(send(db, user, fake_sender, clock), ec.Sent)
    row = token_row(db, user.id)
    assert row.send_count == 1
    assert row.send_window_started_at == clock()


def test_global_daily_cap_fails_and_leaves_the_row_unchanged(db, clock, fake_sender):
    other = ec.create_pending_user(db, "Other", "other@example.com", hash_password("x"))
    send(db, other, fake_sender, clock, daily_limit=1)
    user = make_user(db)
    before = snapshot(token_row(db, user.id))

    assert send(db, user, fake_sender, clock, daily_limit=1) == ec.SendFailed("daily_cap")
    assert snapshot(token_row(db, user.id)) == before
    assert len(fake_sender.messages) == 1


def test_sender_failure_leaves_the_row_unchanged_and_the_old_link_works(db, clock, fake_sender):
    user = make_user(db)
    send(db, user, fake_sender, clock)
    old = raw_token(fake_sender.messages[0])
    before = snapshot(token_row(db, user.id))

    clock.advance(timedelta(minutes=30))
    fake_sender.fail = EmailSendError("http_500")
    assert send(db, user, fake_sender, clock) == ec.SendFailed("provider_error")
    assert snapshot(token_row(db, user.id)) == before

    assert ec.confirm(db, old, clock()) == ec.Confirmed()


def test_failed_first_send_starts_no_cooldown(db, clock, fake_sender):
    user = make_user(db)
    fake_sender.fail = EmailSendError("timeout")
    assert send(db, user, fake_sender, clock) == ec.SendFailed("provider_error")

    fake_sender.fail = None
    assert isinstance(send(db, user, fake_sender, clock), ec.Sent)


def test_user_without_a_token_row(db, clock, fake_sender):
    user = User(name=NAME, email=EMAIL, password="x", status=USER_STATUS_PENDING)
    db.add(user)
    db.commit()

    assert send(db, user, fake_sender, clock) == ec.SendFailed("no_token_row")


# confirmation_status


def test_confirmation_status_cases(db, clock, fake_sender):
    user = make_user(db)
    assert ec.confirmation_status(db, user, clock()) == (None, None)

    first = clock()
    send(db, user, fake_sender, clock)
    assert ec.confirmation_status(db, user, clock()) == (first, first + timedelta(minutes=20))

    for _ in range(4):
        clock.advance(timedelta(minutes=20))
        send(db, user, fake_sender, clock)
    last = clock()
    assert ec.confirmation_status(db, user, clock()) == (last, first + timedelta(hours=24))

    clock.set(first + timedelta(hours=25))
    last_sent_at, available_at = ec.confirmation_status(db, user, clock())
    assert last_sent_at == last
    assert available_at < clock()


# Confirming


def test_confirm_activates_and_a_second_confirm_is_already_confirmed(db, clock, fake_sender):
    user = make_user(db)
    send(db, user, fake_sender, clock)
    raw = raw_token(fake_sender.messages[0])

    assert ec.confirm(db, raw, clock()) == ec.Confirmed()
    db.expire_all()
    assert db.get(User, user.id).status == USER_STATUS_ACTIVE
    assert ec.confirm(db, raw, clock()) == ec.AlreadyConfirmed()


def test_a_new_send_cancels_the_earlier_link(db, clock, fake_sender):
    user = make_user(db)
    send(db, user, fake_sender, clock)
    clock.advance(timedelta(minutes=20))
    send(db, user, fake_sender, clock)
    old, new = (raw_token(m) for m in fake_sender.messages)

    assert ec.confirm(db, old, clock()) == ec.Invalid()
    assert ec.confirm(db, new, clock()) == ec.Confirmed()


def test_token_expires_exactly_24_hours_after_its_send(db, clock, fake_sender):
    user = make_user(db)
    send(db, user, fake_sender, clock)
    raw = raw_token(fake_sender.messages[0])

    assert ec.confirm(db, raw, clock() + timedelta(hours=24)) == ec.Invalid()
    assert ec.confirm(db, raw, clock() + timedelta(hours=23, minutes=59)) == ec.Confirmed()


def test_empty_long_and_unknown_tokens_are_invalid(db, clock):
    assert ec.confirm(db, "", clock()) == ec.Invalid()
    assert ec.confirm(db, "a" * 200, clock()) == ec.Invalid()
    assert ec.confirm(db, "not-a-real-token", clock()) == ec.Invalid()


# Concurrency


def test_two_concurrent_sends_for_one_user_send_one_email(db, engine, clock):
    user_id = make_user(db).id
    Session = sessionmaker(bind=engine, autoflush=False)
    entered, release = threading.Event(), threading.Event()
    sender_a = FakeEmailSender(block=(entered, release))
    sender_b = FakeEmailSender()
    results: dict[str, object] = {}

    def run(name, sender):
        session = Session()
        try:
            user = session.get(User, user_id)
            results[name] = ec.send_confirmation(session, user, sender, clock(), 80, BASE_URL)
        finally:
            session.close()

    thread_a = threading.Thread(target=run, args=("a", sender_a))
    thread_b = threading.Thread(target=run, args=("b", sender_b))
    thread_a.start()
    assert entered.wait(10), "thread A never reached the sender"
    thread_b.start()
    thread_b.join(0.5)
    # Consistent with B waiting on A's row lock.
    assert thread_b.is_alive()
    release.set()
    thread_a.join(10)
    thread_b.join(10)

    assert isinstance(results["a"], ec.Sent)
    assert isinstance(results["b"], ec.Cooldown)
    assert len(sender_a.messages) + len(sender_b.messages) == 1


# Privacy


def test_logs_never_contain_the_address_name_or_token(db, clock, fake_sender, caplog):
    caplog.set_level(logging.INFO)
    user = make_user(db)
    send(db, user, fake_sender, clock)
    raw = raw_token(fake_sender.messages[0])
    ec.confirm(db, raw, clock())
    ec.confirm(db, raw, clock())

    assert caplog.records, "expected log lines"
    assert EMAIL not in caplog.text
    assert NAME not in caplog.text
    assert raw not in caplog.text
    sends = [r.getMessage() for r in caplog.records if r.getMessage().startswith("email.send ")]
    assert len(sends) == 1 and "outcome=sent" in sends[0]

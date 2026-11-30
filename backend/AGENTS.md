# My Personal Balance - Backend

FastAPI, SQLAlchemy 2, Postgres, JWT auth. Read the root [`AGENTS.md`](../AGENTS.md) first: it has the domain tables, conventions, and commit rules. Route-to-page mapping is in [`docs/api-map.md`](../docs/api-map.md).

## Commands

Use uv. `pyproject.toml` and `uv.lock` are committed together.

```bash
uv sync                                  # install
uv add <package>==<version>              # add a dependency (updates both files)
uv run alembic upgrade head              # migrate (the container also does this at startup)
uv run pytest                            # tests
kiri exec -it balance-api python -m app.scripts.seed   # demo data in compose
```

## Layout

```text
app/
├── main.py       app, CORS, routers under /api
├── api/          HTTP handlers, one router per resource; deps.py has get_current_user,
│                 get_email_sender and get_clock
├── core/         config, database session, security (JWT, direct bcrypt), currency, default_tags,
│                 logging (stdout, log_event)
├── models/       SQLAlchemy tables (column definitions live here)
├── schemas/      Pydantic request and response models
├── services/     dashboard_insights.py (dashboard rules), import_service.py (CSV/XLSX parsing),
│                 currency_totals.py (per-currency grouping for balances and totals),
│                 email_sender.py (Resend and console senders),
│                 email_confirmation.py (tokens, sending limits, confirming)
└── scripts/      seed.py
alembic/versions/ migrations (add a new revision, never edit an applied one)
tests/            pytest suite, fixtures in conftest.py
```

New logic goes in `app/services/` as plain functions that take a `Session` or data and can be tested without HTTP. The `_helpers` in `api/transactions.py` are legacy (see the root thin-handlers rule).

## Rules

- Every query filters by the caller's `user_id`. Look up owned rows and return 404 when missing, not 403.
- Money is `Decimal` end to end. Never cast to `float` in new code.
- Totals must not mix currencies. Group by currency: account balances by the account's currency, transaction totals by the transaction's own `currency` (`specs/per-currency-balances-and-transaction-totals.md`).
- Queries over all accounts must skip one side of each transfer pair, and must count either the split parent or its parts, never both.

## Logging

`app/core/logging.py` sends Python logging to stdout, one line per event. Use `log_event(logger, "area.event", level, key=value, ...)`; keys are sorted. Vercel runtime logs and `kiri logs balance-api` both read stdout.

Log the `user_id`, never email addresses, names, passwords, tokens, token hashes, confirmation links, provider response bodies, or API keys. The console email sender is the one exception: in local runs it logs the confirmation link.

## Email confirmation

New users register as `PENDING` and log in only after opening the emailed link (`specs/email-confirmation-on-registration.md`). Token, cooldown, cap, and confirm logic is in `services/email_confirmation.py`; the handlers in `api/auth.py` only map results to responses.

- Every path that issues a JWT must check `users.status`. `get_current_user` and the classifier don't, because a `PENDING` user never gets a token.
- Keep auth routes under `/auth/`: the frontend's logout interceptor ignores 401 and 403 only there.
- `EMAIL_BACKEND=console` (the default) logs the link instead of sending. `EMAIL_BACKEND=resend` needs `RESEND_API_KEY`. `EMAIL_FROM` defaults to Resend's test sender `onboarding@resend.dev`, which delivers only to the Resend account owner.
- `EMAIL_CONFIRMATION_REQUIRED=false` is the rollback switch: new users are `ACTIVE` and login skips the status check.
- Datetimes inside an `HTTPException` detail must go through `to_utc_z`: FastAPI doesn't encode `detail`, so a raw `datetime` turns the response into a 500.
- In tests, the `client` fixture installs `FakeEmailSender` and `FakeClock` (from `conftest.py`), and an autouse fixture pins the email settings, so no test can send real email. Change a setting with `monkeypatch.setattr(settings, ...)`.

## Import

`services/import_service.py` reads CSV or XLSX. The column names come from the account's `account_import_mappings` row. The fallback names are `date`, `description`, `amount`, and optional `currency` and `tag_id`. A blank currency falls back to the account currency.

## Tests

Python 3.14 (`.python-version`). `httpx2` is a runtime dependency: the Resend sender uses it, and Starlette's test client prefers it over `httpx`.

Pure function tests need no database. `test_import_service.py` and `test_security.py` pin parser and hashing behavior; tests named `test_current_*` lock in known quirks and change only with a spec. `test_security.py` holds a stored passlib-era hash that must keep verifying. API tests use a real Postgres database, `balance_test`, on the compose `db` service (`localhost:5432`). It is created on first run and kept separate from `balance`. Set `TEST_DATABASE_URL` to use another one. Do not switch to SQLite: the queries rely on Postgres behavior.

## Known issues

Not fixed yet. Do not "fix" them as a side effect of other work; each needs its own spec.

- `GET /transactions` adds a remainder row for partly split transactions with a negative `id` and the description `Missing Spllited Transactions` (typo). The frontend relabels it.

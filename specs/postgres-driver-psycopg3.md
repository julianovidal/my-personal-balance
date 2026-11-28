# Postgres driver: psycopg 3

## Problem

The backend deployed on Vercel crashes on import:

```
File "app/core/database.py", line 11
  engine = create_engine(settings.database_url, future=True)
File ".../sqlalchemy/dialects/postgresql/psycopg.py", in import_dbapi
  import psycopg
ModuleNotFoundError: No module named 'psycopg'
```

Neon's Vercel integration sets `DATABASE_URL` as `postgresql://…`. SQLAlchemy 2.1 maps a bare `postgresql://` to the psycopg 3 driver (2.0 mapped it to psycopg2). Both services pin `sqlalchemy==2.1.9` but only installed `psycopg2-binary`, so any URL without an explicit `+psycopg2` failed.

## Change

- Both services depend on `psycopg[binary]==3.3.9` instead of `psycopg2-binary`. The pin is the same in both, like every shared package.
- Default and example URLs use `postgresql+psycopg://`: `app/core/config.py` in both services, `backend/alembic.ini`, `backend/.env.example`, `compose.yml`, the test database URL in `backend/tests/conftest.py`, and the replay benchmark docstring.
- A bare `postgresql://` URL now works unchanged, because it selects the same driver. Hosted providers such as Neon can be used with the URL they hand out.

## Out of scope

- `postgres://` URLs (the short scheme) are still rejected by SQLAlchemy. Neon's `DATABASE_URL` uses `postgresql://`; use that variable, not `POSTGRES_URL`.
- Connection pooling for serverless (`NullPool`, Neon's pooled host) is a separate change.
- Migrations do not run on Vercel. Run `alembic upgrade head` against the unpooled URL (`DATABASE_URL_UNPOOLED`) once per schema change.

## Upgrade note

A local `backend/.env` that still says `postgresql+psycopg2://` fails with `No module named 'psycopg2'`. Change the scheme to `postgresql+psycopg://`. Compose sets `DATABASE_URL` itself, so containers are not affected by a stale `.env` URL.

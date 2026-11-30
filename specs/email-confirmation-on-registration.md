# Spec: Confirm email addresses on registration

Full design, with its alternatives and review history: `docs/designs/email-confirmation-on-registration.md`.

## Problem

Open public sign-up is a product goal. Today `POST /api/auth/register` creates a user for any address, and the frontend logs in right away. Nothing proves the address belongs to the person who typed it. Email confirmation is what makes open sign-up acceptable: only users who can read the inbox they gave can log in.

Accepted gaps: bots with disposable inboxes still pass, and someone can squat another person's address by registering and never confirming. The password-reset follow-up closes the squatting gap.

## States and transitions

`users.status` is `PENDING` or `ACTIVE`.

- Register (with `EMAIL_CONFIRMATION_REQUIRED` on) creates the user as `PENDING` and sends one confirmation email.
- Opening a valid link sets `ACTIVE`. Nothing ever sets a user back to `PENDING`.
- Every user that existed before the migration, the seeded demo user, and every user created with `EMAIL_CONFIRMATION_REQUIRED` off is `ACTIVE`.

## Data model

- `users.status`: `String(16)`, NOT NULL, `server_default 'ACTIVE'`, CHECK `ck_users_status`.
- `user_tokens`: one row per `(user_id, purpose)`. `purpose` is `email_confirmation` (password reset is a later purpose). Columns: `token_hash` (unique, SHA-256 hex), `expires_at`, `used_at`, `last_sent_at`, `send_count`, `send_window_started_at`, `created_at`. Each successful send overwrites `token_hash`, which cancels the earlier link.
- Migration `20261130_0006` only adds; existing rows become `ACTIVE` through the default.

## Tokens and links

- The raw token is `secrets.token_urlsafe(32)`. Only its SHA-256 hash is stored.
- A token works once and expires 24 hours after it was sent.
- The link is `{FRONTEND_BASE_URL}/confirm-email#token=<raw>`. The fragment keeps the token out of server logs and `Referer` headers.
- The link opens a frontend page that POSTs the token. A GET never confirms, because mail scanners open links.

## Sending limits

- A 20-minute cooldown between emails to one user. The registration email counts.
- At most 5 emails per user in a rolling 24 hours.
- At most `EMAIL_DAILY_SEND_LIMIT` (default 80) emails in 24 hours across all users. The count is approximate under concurrent registrations.
- The send runs inside the request with a 10-second timeout, while holding a row lock (`SELECT … FOR UPDATE`) on the user's token row. A failed send rolls back: the row is unchanged, no cooldown starts, and the earlier link keeps working.
- A failed send never deletes the user. Register still returns 201 with `email_sent: false`, and the user recovers through login and resend.

## Endpoints

All under `/api/auth`, so the frontend's logout interceptor ignores their 401 and 403. Times are ISO 8601 UTC ending in `Z`. New errors use `{"detail": {"code": ..., ...}}`.

| Endpoint | Success | Errors |
| --- | --- | --- |
| `POST /auth/register` | 201 `{id, name, email, status, email_sent}` | 400 `"Email already registered"` (unchanged), 422 |
| `POST /auth/login` | 200 `{access_token, token_type}` | 401 `"Invalid credentials"` (checked first), 403 `EMAIL_NOT_CONFIRMED {last_sent_at, resend_available_at}` |
| `POST /auth/resend-confirmation` `{email, password}` | 200 `{status: "sent", last_sent_at}` or `{status: "already_confirmed", last_sent_at: null}` | 401, 429 `RESEND_COOLDOWN {last_sent_at, resend_available_at}`, 429 `RESEND_DAILY_LIMIT {resend_available_at}`, 503 `EMAIL_SEND_FAILED` |
| `POST /auth/confirm-email` `{token}` | 200 `{status: "confirmed" \| "already_confirmed"}` | 400 `TOKEN_INVALID` (expired, replaced, malformed, unknown; never 422) |

Rule: a `PENDING` user never receives a JWT, so `get_current_user` and the classifier don't check status. Every future path that issues a JWT must check `users.status`.

## Frontend

- `register` logs in only when the response has no `status` or `status: "ACTIVE"`. Otherwise `LoginPage` shows "Check your inbox at {email}. The link expires in 24 hours." This keeps the frontend working against the old backend.
- A 403 `EMAIL_NOT_CONFIRMED` shows a not-confirmed view with a "Send a new confirmation email" button that posts the held email and password. `already_confirmed` logs in.
- `/confirm-email` is a public route. It reads the token from the hash, clears it, posts once, and goes to `/login` with a notice: "Your email is confirmed. Log in to continue." or "This confirmation link is invalid or has expired. Log in to get a new one."
- Times show in the browser's time zone, formatted `14:05`, with `Dec 1, 14:05` when the day differs.
- Every message lives in `AUTH_MESSAGES` (`frontend/src/lib/auth-errors.ts`).

## Configuration

`EMAIL_BACKEND` (`console` default, or `resend`), `RESEND_API_KEY` (required for `resend`), `EMAIL_FROM` (default `Balance <onboarding@resend.dev>`), `FRONTEND_BASE_URL`, `EMAIL_DAILY_SEND_LIMIT`, `EMAIL_CONFIRMATION_REQUIRED` (default `true`), `LOG_LEVEL`.

`onboarding@resend.dev` is Resend's test sender and delivers only to the Resend account owner's address. Until a domain is verified, registrations with any other address stay `PENDING` with `email_sent: false`.

`EMAIL_CONFIRMATION_REQUIRED=false` is the rollback switch: register creates `ACTIVE` users without email, and login skips the status check, so `PENDING` users can log in again.

## Logging

Backend logs go to stdout, one line per event, `event key=value`. Events: `email.send`, `email.confirm`, `auth.login_refused`, `email.resend_refused`, all keyed by `user_id`. Never log email addresses, names, passwords, tokens, hashes, links, provider response bodies, or the API key. The console sender (local runs only) logs the link.

## Tests

- Backend: service tests with a fake clock and fake sender (cooldown and cap boundaries, failed sends, cancellation by resend, expiry, concurrency through the row lock, log privacy); API tests for every endpoint and error code; the sender against a mock transport.
- Frontend: LoginPage views and messages, ConfirmEmailPage (StrictMode posts once), `auth-errors` codes, `formatLocalTime` with explicit time zones, AuthContext register compatibility.

## Rollout

1. Set the backend environment variables with `EMAIL_CONFIRMATION_REQUIRED=false`.
2. Run `alembic upgrade head` on Neon by hand.
3. Deploy the backend, then the frontend.
4. Set `EMAIL_CONFIRMATION_REQUIRED=true`, redeploy the backend, and walk through register, confirm, and resend.

## Out of scope

Password reset, change of email, CAPTCHA, deleting unconfirmed users, admin tools, and branded email templates.

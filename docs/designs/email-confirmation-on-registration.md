# Email Confirmation on Registration

*   **Author:** Juliano Vidal
*   **Status:** Proposed
*   **Date:** 2026-11-30

--------------------------------------------------------------------------------

## Overview

My Personal Balance is moving to open public sign-up. Today anyone can call `POST /api/auth/register` with any email address and start using the app straight away. Nothing checks that the address belongs to the person who typed it.

This design adds an email confirmation step:

- A new user is created with status `PENDING`.
- The backend sends a confirmation link through Resend.
- Opening the link sets the user to `ACTIVE`.
- A `PENDING` user who enters the correct password is refused at login. They can ask for a new email, at most once every 20 minutes and 5 times in 24 hours.
- Every existing user is migrated to `ACTIVE` and is not affected.

The change also adds backend logging, which the project does not have today. Without it, a failed email send leaves no trace.

## The Problem

**What happens today.** `POST /api/auth/register` (`backend/app/api/auth.py:14-24`) creates the user as soon as the email is unused. The frontend then logs in at once (`frontend/src/contexts/AuthContext.tsx:55-58`). As a result:

- A user can register with an address they don't own, or with a typo, and the app never finds out.
- Nothing slows down a script that creates accounts in bulk. Each account adds rows to a finance database that is meant to hold real users' data.
- No email can reach a user, because the app has never proved the address works. The planned password reset depends on that.

No junk sign-ups have been seen yet. The deployment is about to be opened to the public, so this change is preventive.

**What this change solves.** It proves that whoever registered can read the inbox of the address they gave. Only users who pass that check can log in.

**What this change does not solve.**

- **Bots with disposable inboxes.** A script that uses a throwaway-inbox service can receive the link and confirm. Confirmation raises the cost of junk accounts but does not stop them. A CAPTCHA may come later.
- **Email squatting.** Someone can register another person's address and never confirm it. The real owner then gets "Email already registered" and can't sign up. The planned fix is the password-reset follow-up: a successful reset also proves ownership of the inbox, so it will mark a `PENDING` user `ACTIVE`. Until that ships, the gap is accepted.
- **Cost of abuse.** Each registration sends one email. Without limits, a bot could use up the Resend quota (about 100 emails a day on the free tier) and harm the sending domain's reputation. This design adds a per-user cap and a global daily cap, but it can only slow abuse, not prevent it.

## Goals

*   Every user created after the switch-over starts as `PENDING` and cannot log in until they confirm their email address.
*   Every user who existed before the migration, including the seeded demo user `demo@example.com`, stays `ACTIVE` and logs in as before, with no action on their part.
*   A confirmation link is a random token that works once and expires 24 hours after it was sent. Only its SHA-256 hash is stored. Sending a new email cancels the earlier link.
*   A `PENDING` user who enters the correct password sees a "not confirmed" message and can ask for a new email. Inside the 20-minute cooldown, the message shows when the last email was sent, in the browser's local time.
*   A user receives at most 5 confirmation emails in any rolling 24 hours. Across all users, at most `EMAIL_DAILY_SEND_LIMIT` emails are sent per day, 80 by default.
*   If an email fails to send, the user is kept as `PENDING`, no cooldown starts, and the user can recover by logging in and asking for a new email.
*   Confirmation, refusal, and send events are logged to stdout with the user id. Logs never contain an email address, password, token, confirmation link, or API key.
*   Local runs and tests work without a real mail server: `EMAIL_BACKEND=console` prints the link to the log instead of sending it.

## Non-Goals

*   Password reset and change of email address. Both are follow-ups. Password reset will reuse the token table added here.
*   Fixing email squatting (see The Problem).
*   Stopping bots that use disposable inboxes, CAPTCHA, or blocking disposable-email domains.
*   Logging the user in automatically after confirmation. Confirmation leads to the login page, so the link never works as a login credential.
*   Deleting `PENDING` users who never confirm. Doing that needs a scheduled job, and the Vercel setup has none.
*   Checking the user's status in `get_current_user` or in the classifier. A `PENDING` user never receives a JWT, so those checks would never run against one. The spec records this as a rule that any future login path must respect.
*   An admin screen to confirm users by hand or reset their email counters.
*   HTML email templates beyond one plain message with the link.

## Open Questions

*   **Sending domain (deferred)**: Which domain will `EMAIL_FROM` use? It must be verified in Resend (SPF and DKIM DNS records) before sign-up opens to other people. Until then, the author chose to send from Resend's test sender `onboarding@resend.dev`, which delivers only to the Resend account owner's own address. Registrations with any other address stay `PENDING` with `email_sent: false`.
*   **HTTP client for Resend (resolved)**: `httpx2==2.16.2` is installed in the backend's `dev` group and exposes `Client`, `post`, `Timeout`, and `HTTPError`. It moves to runtime dependencies at the same pin. The `resend` SDK is not needed.

## Critical User Journeys (CUJs)

### CUJ 1: A new user registers and confirms

*   **Given**: The address `ana@example.org` is not registered, and Resend is configured with a verified sending domain.
*   **When**: Ana registers with her name, email, and a password.
*   **Then**: The user is stored as `PENDING`, and one confirmation email is sent. The register response contains `email_sent: true`. The frontend does not log in. It shows "Check your inbox at ana@example.org. The link expires in 24 hours."
*   **When**: Ana opens the link within 24 hours.
*   **Then**: The `/confirm-email` page sends the token to the backend. The user becomes `ACTIVE` and the token is marked used. The page goes to `/login` with "Your email is confirmed. Log in to continue." Ana logs in normally.

### CUJ 2: A pending user tries to log in and asks for a new email

*   **Given**: Ana is `PENDING`. Her last email was sent more than 20 minutes ago, and she has received fewer than 5 emails in the last 24 hours.
*   **When**: She logs in with the correct password.
*   **Then**: Login is refused with "Your email is not confirmed yet" and a "Send a new confirmation email" button. A wrong password shows the usual "Wrong email or password." and never reveals the status.
*   **When**: She clicks the button.
*   **Then**: A new email is sent, the earlier link stops working, and the page says when the email was sent.

### CUJ 3: A pending user asks again within 20 minutes

*   **Given**: Ana is `PENDING`, and her last email was sent at 14:05 her local time.
*   **When**: She logs in with the correct password at 14:15 and asks for a new email.
*   **Then**: No email is sent. The page says "We sent the last email at 14:05. You can ask for a new one after 14:25." The times are shown in the browser's local time.

### CUJ 4: A pending user reaches the 24-hour cap

*   **Given**: Ana has received 5 confirmation emails in the last 24 hours.
*   **When**: She asks for another.
*   **Then**: No email is sent. The page says "You've asked for too many emails. Try again after <time>", where <time> is 24 hours after the first of those 5 emails, in local time.

### CUJ 5: A link is opened twice, or after it was replaced or expired

*   **Given**: Ana confirmed with a link and later opens the same link again.
*   **Then**: She sees the same success message, "Your email is confirmed. Log in to continue."
*   **Given**: Ana opens a link that is older than 24 hours, was replaced by a newer email, or was mangled.
*   **Then**: She sees "This confirmation link is invalid or has expired. Log in to get a new one." The page does not say which of these happened.

### CUJ 6: The email fails to send at registration

*   **Given**: Resend is down, the request times out, or the global daily cap has been reached.
*   **When**: Ana registers.
*   **Then**: The user is still created as `PENDING`. The response contains `email_sent: false`, and a warning is logged with her user id and the reason. No cooldown starts. The frontend says "Your account was created, but we couldn't send the confirmation email. Log in in a few minutes to get one." When she logs in later, she can ask for an email straight away.

### CUJ 7: An existing user after the migration

*   **Given**: A user registered before this change, or the seeded demo user.
*   **When**: The migration runs and the user logs in.
*   **Then**: The user is `ACTIVE`, logs in as before, and receives no email. JWTs that were already issued keep working.

### CUJ 8: Someone re-registers an existing email

*   **Given**: `ana@example.org` already exists, as `PENDING` or `ACTIVE`.
*   **When**: Anyone registers with that address.
*   **Then**: The response is the same 400 "Email already registered" as today, and no email is sent. The frontend adds: "If you haven't confirmed it yet, log in to get a new link."

## Technical Plan (Architecture)

### Components and data flow

```text
 Browser (React SPA, frontend/)                    Backend (FastAPI, backend/)                 External
 ─────────────────────────────                     ───────────────────────────                 ────────
 LoginPage  ── POST /api/auth/register ──────────▶ auth.register
   │                                                 └─ services/email_confirmation
   │                                                      ├─ users (status=PENDING)  ◀──▶ Postgres
   │                                                      ├─ user_tokens (row lock)  ◀──▶ (Neon / compose)
   │                                                      └─ services/email_sender ──────▶ Resend API
   │                                                                                        (or console log)
   ├────── POST /api/auth/login ─────────────────▶ auth.login
   │         403 EMAIL_NOT_CONFIRMED ◀──────────────  (password checked first)
   ├────── POST /api/auth/resend-confirmation ───▶ auth.resend_confirmation ── same send path as register
   │
 ConfirmEmailPage (/confirm-email#token=…)
   └────── POST /api/auth/confirm-email ─────────▶ auth.confirm_email
             then navigate to /login with a notice     └─ services/email_confirmation.confirm()

 Inbox ◀── email with link {FRONTEND_BASE_URL}/confirm-email#token=<random>
```

The handlers in `backend/app/api/auth.py` stay thin. They parse the request, call a service function, and turn its result into a response. All token, cooldown, cap, and status logic lives in `backend/app/services/email_confirmation.py`. Building and sending the email lives in `backend/app/services/email_sender.py`. All new endpoints sit under `/api/auth/`, so the frontend's logout interceptor (`frontend/src/api/session.ts:15`) ignores their 401 and 403 responses. The spec records this as a rule.

### Data model

**`users.status`** (new column)

- `String(16)`, NOT NULL, `server_default='ACTIVE'`, with a CHECK constraint `status IN ('PENDING', 'ACTIVE')`.
- The default is `ACTIVE` so that every row that exists at migration time, every row the seed creates, and every `User(...)` built in a test fixture is `ACTIVE` without code changes. Only `register` sets `PENDING`, explicitly.
- It is a plain string with a CHECK, not a native Postgres enum, so the downgrade is a column drop and adding a value later is a constraint change.

**`user_tokens`** (new table), one row per user and purpose:

| Column | Type | Notes |
| --- | --- | --- |
| `id` | integer PK | |
| `user_id` | FK `users.id`, `ON DELETE CASCADE`, NOT NULL | |
| `purpose` | `String(32)`, NOT NULL, CHECK `IN ('email_confirmation')` | `password_reset` is added by the follow-up. |
| `token_hash` | `String(64)`, nullable, unique | Hex SHA-256 of the raw token. NULL until the first successful send. |
| `expires_at` | `DateTime(timezone=True)`, nullable | `sent_at + 24 h`. |
| `used_at` | `DateTime(timezone=True)`, nullable | Set when the link confirms the user. Cleared by the next send. |
| `last_sent_at` | `DateTime(timezone=True)`, nullable | Time of the last *successful* send. Drives the 20-minute cooldown. |
| `send_count` | integer, NOT NULL, default 0 | Successful sends in the current 24-hour window. |
| `send_window_started_at` | `DateTime(timezone=True)`, nullable | Start of the current 24-hour window. |
| `created_at` | `DateTime(timezone=True)`, NOT NULL, `server_default=now()` | |

Unique constraint on `(user_id, purpose)`. Postgres allows many NULLs in a unique column, so rows with no token yet don't collide on `token_hash`.

Overwriting `token_hash` on each send is what cancels the earlier link: the old hash no longer exists anywhere, so the old link matches nothing.

### Tokens

- Raw token: `secrets.token_urlsafe(32)`, which is 43 URL-safe characters with 256 bits of randomness. It exists only in memory and in the email.
- Stored: `hashlib.sha256(raw.encode()).hexdigest()`. SHA-256 without a salt is enough here: the input is 256 random bits, so a stolen hash can't be reversed by guessing, and a slow hash like bcrypt would only add latency.
- The link puts the token in the URL **fragment**: `{FRONTEND_BASE_URL}/confirm-email#token=<raw>`. Browsers never send the fragment to a server, so the token doesn't reach Vercel's request logs or a `Referer` header. The confirm page reads it from the router location's hash and removes it from the address bar with a `replace` navigation before posting.
- The link opens a frontend page that POSTs the token. It never confirms through a GET, because mail scanners (Gmail, Outlook Safe Links) open links before the user does.

### Sending an email: one path for register and resend

`send_confirmation(db, user, sender, now, …)` in `email_confirmation.py` (signature abbreviated; the full one is in the Detailed Implementation Plan, item 17). The author chose a row lock held across the Resend call:

```text
BEGIN
  row := SELECT * FROM user_tokens
         WHERE user_id = :user AND purpose = 'email_confirmation'
         FOR UPDATE                                   -- a second request for this user waits here
  window_open := row.send_window_started_at IS NOT NULL
                 AND row.send_window_started_at > now - 24h
  if row.last_sent_at IS NOT NULL AND row.last_sent_at > now - 20min:
      ROLLBACK; return Cooldown(last_sent_at, available_at = last_sent_at + 20min)
  if window_open AND row.send_count >= 5:
      ROLLBACK; return UserCap(available_at = send_window_started_at + 24h)
  sent_today := SELECT coalesce(sum(send_count), 0) FROM user_tokens
                WHERE purpose = 'email_confirmation'
                  AND send_window_started_at > now - 24h
  if sent_today >= EMAIL_DAILY_SEND_LIMIT:
      ROLLBACK; log warning; return SendFailed(reason = daily_cap)
  raw := token_urlsafe(32)
  try sender.send(to = user.email, link = …#token=raw)        -- 10-second timeout
  except: ROLLBACK; log warning; return SendFailed(reason = provider_error)
  UPDATE row SET token_hash = sha256(raw), expires_at = now + 24h, used_at = NULL,
                 last_sent_at = now,
                 send_count = (window_open ? send_count + 1 : 1),
                 send_window_started_at = (window_open ? send_window_started_at : now)
COMMIT
return Sent(last_sent_at = now)
```

- **On failure the row is unchanged.** The rollback discards nothing, because nothing was written, and the lock is released. The earlier link, if any, still works, and no cooldown starts.
- **Concurrency.** A second request for the same user blocks on `FOR UPDATE` until the first commits, then sees the new `last_sent_at` and returns a cooldown. Two users never block each other. The daily-cap sum is not locked across users, so a burst of registrations can exceed the cap by a few emails. That is accepted.
- **Clock.** `now` is read once per request from an injectable clock (`datetime.now(timezone.utc)` by default), so tests can move time. Vercel instances are NTP-synced, so clock skew is seconds against a 20-minute window.
- **Cost.** A transaction and one database connection stay open for the length of the Resend call, at most 10 seconds. That's acceptable for sign-up traffic. Revisit it if registrations ever come in bursts large enough to exhaust Neon's connection limit.
- **Vercel.** The send runs inside the request, before the response is returned. Nothing runs after the response, because Vercel may freeze the function then.

### Confirming

`confirm(db, raw_token, now)`:

```text
h := sha256(raw_token)
BEGIN
  row := SELECT … FROM user_tokens JOIN users WHERE token_hash = h FOR UPDATE
  if row is None:                            return Invalid      -- unknown, malformed, or replaced
  if row.used_at IS NOT NULL:                return AlreadyConfirmed if user.status = ACTIVE else Invalid
  if row.expires_at <= now:                  return Invalid
  UPDATE user_tokens SET used_at = now WHERE id = row.id
  UPDATE users SET status = 'ACTIVE' WHERE id = row.user_id
COMMIT
return Confirmed
```

A double click runs this twice. The second run waits on the lock, then sees `used_at` set and returns `AlreadyConfirmed`, which the frontend shows as the same success message.

### Endpoints

All under `/api/auth`. Times are ISO 8601 UTC with a `Z` suffix. Error bodies keep FastAPI's `{"detail": …}` envelope, but `detail` becomes an object with a stable `code` for the new errors:

```json
{"detail": {"code": "RESEND_COOLDOWN", "last_sent_at": "2026-11-30T17:05:00Z", "resend_available_at": "2026-11-30T17:25:00Z"}}
```

| Endpoint | Request | Success | Errors |
| --- | --- | --- | --- |
| `POST /auth/register` (changed) | `{name, email, password}` | **201** `{id, name, email, status, email_sent}`. Creates the user as `PENDING` and an empty `user_tokens` row in one commit, then runs `send_confirmation`. A failed send still returns 201 with `email_sent: false`. | 400 `"Email already registered"` (unchanged string), 422 validation (unchanged) |
| `POST /auth/login` (changed) | `{email, password}` | 200 `{access_token, token_type}` (unchanged) | 401 `"Invalid credentials"` (unchanged; always checked first). **403** `{code: EMAIL_NOT_CONFIRMED, last_sent_at, resend_available_at}` when the password is right and the status is `PENDING`. `last_sent_at` is null if no email ever went out. |
| `POST /auth/resend-confirmation` (new) | `{email, password}` | 200 `{status: "sent", last_sent_at}`; or 200 `{status: "already_confirmed"}` for an `ACTIVE` user, with no email sent | 401 `"Invalid credentials"` (same as login), **429** `RESEND_COOLDOWN {last_sent_at, resend_available_at}`, **429** `RESEND_DAILY_LIMIT {resend_available_at}`, **503** `EMAIL_SEND_FAILED` (provider error or global cap) |
| `POST /auth/confirm-email` (new) | `{token}` | 200 `{status: "confirmed"}` or 200 `{status: "already_confirmed"}` | **400** `TOKEN_INVALID` (expired, replaced, or unknown) |

`get_current_user` and the classifier don't change. A `PENDING` user never receives a JWT, and the spec states that every future path that issues a JWT must check `status`.

### Configuration

New fields in `backend/app/core/config.py`, documented in `backend/.env.example`:

| Setting | Default | Purpose |
| --- | --- | --- |
| `EMAIL_BACKEND` | `console` | `resend` sends through Resend. `console` logs the link at INFO and sends nothing. |
| `RESEND_API_KEY` | empty | Required when `EMAIL_BACKEND=resend`. Startup fails if it is missing. |
| `EMAIL_FROM` | `Balance <onboarding@resend.dev>` | Sender address. `onboarding@resend.dev` is Resend's test sender, which delivers only to the Resend account owner's address. Switch to an address on a verified domain before opening sign-up. |
| `FRONTEND_BASE_URL` | `http://localhost:5173` | Base for the link. Set per Vercel environment, so preview deployments don't email production links. |
| `EMAIL_DAILY_SEND_LIMIT` | `80` | Global cap across all users per rolling 24 hours. |
| `EMAIL_CONFIRMATION_REQUIRED` | `true` | Rollout and rollback switch. When `false`, register creates `ACTIVE` users and sends no email, and login doesn't check status. Existing `PENDING` users can then log in. |
| `LOG_LEVEL` | `INFO` | Root log level. |

The 24-hour expiry, the 20-minute cooldown, and the 5-per-24-hours cap are module constants in `email_confirmation.py`, not settings. Nothing in the goals calls for tuning them per environment.

### Email sender

`email_sender.py` defines a small `EmailSender` protocol with one method, `send(to, subject, text, html, link)`, and two implementations:

- `ResendEmailSender` makes one `POST https://api.resend.com/emails` with `Authorization: Bearer <key>` and a 10-second timeout. It returns Resend's message id and raises `EmailSendError` on any non-2xx response, timeout, or connection error.
- `ConsoleEmailSender` logs exactly `email.console link=<url>`, with no address, name, subject or body. `send()` receives the link as its own parameter for this. This is the only place a link is ever logged, and only in local runs.

A FastAPI dependency `get_email_sender()` picks the sender from settings. Tests override it with a fake that records messages, the same way they override `get_db`.

The email is one plain-text body with a minimal HTML twin: a greeting with the user's name, the link, "This link expires in 24 hours", and "If you didn't create an account, ignore this email."

### Logging

`backend/app/core/logging.py` exposes `configure_logging(level)`, called once from `app/main.py`. It sends Python's standard `logging` to stdout, one line per event, in the form `<time> <level> <logger> <event> key=value …`. Vercel runtime logs and `kiri logs balance-api` both capture stdout.

Events added by this change, all keyed by `user_id`:

- `email.send outcome=sent|failed|daily_cap purpose=email_confirmation message_id=… reason=…`
- `email.confirm outcome=confirmed|already_confirmed|invalid`
- `auth.login_refused reason=not_confirmed`
- `email.resend_refused reason=cooldown|user_cap`

The privacy rule goes into `backend/AGENTS.md` and the spec: never log email addresses, names, passwords, raw tokens, token hashes, links (except the console sender in local runs), or the API key. For a provider error, log the HTTP status and Resend's error `name`, not the response body, because the body can echo the recipient address.

### Frontend

- **`AuthContext.register`** stops logging in when the response says `status: "PENDING"`, and returns the response instead. If the response has no `status`, or `status: "ACTIVE"`, it logs in as before. This keeps the new frontend correct against both the old backend and a backend with `EMAIL_CONFIRMATION_REQUIRED=false`, so the frontend can deploy first.
- **`LoginPage`** gains three states besides the forms:
  - *check inbox*, after a pending registration: "Check your inbox at <email>. The link expires in 24 hours." Or the `email_sent: false` text from CUJ 6.
  - *not confirmed*, after a 403 `EMAIL_NOT_CONFIRMED`: the message, the last-sent time if there is one, and a "Send a new confirmation email" button. The typed email and password stay in form state and are posted to `/auth/resend-confirmation`. The button stays enabled except while a request is in flight. Inside the cooldown, a click gets the 429 and shows the cooldown message.
  - *notice*, a banner read from router navigation state, set by the confirm page: success or invalid-link text.
- **`ConfirmEmailPage`** at the public route `/confirm-email`, outside `ProtectedRoute`. It reads `#token=`, clears the hash, POSTs once (guarded against React StrictMode's double effect), then navigates to `/login` with the notice. With no token in the hash, it goes straight to the invalid-link notice.
- **`auth-errors.ts`** learns the object form of `detail`. A new `getAuthError(error)` returns the `code` and times. `getAuthErrorMessage` maps each code to its user-facing text, so no object ever reaches the "Something went wrong" fallback. The 401 mapping doesn't change.
- Times are formatted with `Intl.DateTimeFormat` in the browser's time zone (hours and minutes, plus the date when it isn't today). `toISOString()` is never used for display.

### Rollout

1. Verify the sending domain in Resend (SPF and DKIM).
2. Set the new variables on the backend Vercel project for each environment, with `EMAIL_CONFIRMATION_REQUIRED=false` at first.
3. Run `alembic upgrade head` on Neon by hand, against `DATABASE_URL_UNPOOLED`. The migration only adds things, and the defaults keep every user `ACTIVE`, so the old backend keeps working on the new schema.
4. Deploy the backend, then the frontend. With the switch off, behaviour is unchanged.
5. Set `EMAIL_CONFIRMATION_REQUIRED=true` and redeploy the backend. Register a test address in production and walk through CUJs 1 to 3.

**Rollback:** set `EMAIL_CONFIRMATION_REQUIRED=false` and redeploy. Every user, including `PENDING` ones, can log in again. No schema rollback is needed. `alembic downgrade` drops `user_tokens` and `users.status`, after which former `PENDING` users are ordinary users.

## Alternatives Considered

### Alternative A: Registration on/off switch or an email allowlist

*   **Pros**: About 10 lines of code. Blocks every junk sign-up. No third-party service, DNS setup, or new screens.
*   **Cons**: Rules out open public sign-up, and someone has to add every new user by hand.
*   **Reason for Rejection**: Rejected by author: open public sign-up is a product goal, and this alternative cannot provide it.

### Alternative B: Token built by hashing user data (for example email plus timestamp)

*   **Pros**: Nothing to store. The server can recompute the token to check it.
*   **Cons**: Anyone who knows the recipe and the inputs can forge a link. Expiry and single use need extra state anyway.
*   **Reason for Rejection**: Rejected by author: a random 256-bit token with only its SHA-256 hash stored can't be guessed or forged, and a database leak exposes no working links.

### Alternative C: Signed JWT in the link, with no stored token

*   **Pros**: No token table. Expiry is built into the JWT, and the backend already signs JWTs.
*   **Cons**: A signed token stays valid until it expires, so "a resend cancels earlier links" and "works once" both need stored state anyway. The links are also long, and a leaked `SECRET_KEY` would let anyone forge confirmations.
*   **Reason for Rejection**: Rejected: it can't meet the single-use and cancel-on-resend decisions without the same stored state that the token table provides.

### Alternative D: Token columns on `users` instead of a `user_tokens` table

*   **Pros**: The smallest schema change: no new model, no join, no new name in the conftest TRUNCATE list.
*   **Cons**: The planned password reset would need a second set of the same columns on `users`. Send counters and timestamps for unrelated purposes would mix in one row.
*   **Reason for Rejection**: Rejected by author: a `user_tokens` table with a `purpose` column takes the password-reset tokens of the follow-up with no further schema change.

### Alternative E: Keep every unexpired link valid after a resend (a history of tokens)

*   **Pros**: Clicking an older email still works, so "I opened the first email and it failed" can't happen.
*   **Cons**: Several live links per user, and a growing table that needs cleanup with no scheduler available. The per-user counter would need counting across rows.
*   **Reason for Rejection**: Rejected by author: only the newest link works. One row per user and purpose makes the overwrite itself the cancellation.

### Alternative F: Overwrite a `PENDING` user when the same email registers again

*   **Pros**: Frees an address held by a squatter, and a user who forgot their first password can start over.
*   **Cons**: The real owner registers. A squatter registers the same address again with their own password before the owner clicks. The owner then confirms, and the account is `ACTIVE` with the squatter's password.
*   **Reason for Rejection**: Rejected: it hands the account to whoever registered last. Squatting is left to the password-reset follow-up, where the new password is set through the inbox link.

### Alternative G: Delete `PENDING` users automatically after 24 hours

*   **Pros**: Frees squatted addresses and removes abandoned rows.
*   **Cons**: A squatter can simply register again every day. It also needs a scheduled job, which the Vercel setup has none of.
*   **Reason for Rejection**: Rejected: slow against squatting, and it adds infrastructure for little gain.

### Alternative H: A confirmation link that activates the user directly through a backend GET

*   **Pros**: No confirm page in the frontend. One click finishes everything.
*   **Cons**: Gmail, Outlook Safe Links, and company scanners open links before the user does. The scanner would use up the single-use token, and the user's real click would show "invalid".
*   **Reason for Rejection**: Rejected: a frontend page that POSTs the token is safe from scanners that only follow GET links.

### Alternative I: Log the user in automatically after confirming

*   **Pros**: One step less for the user.
*   **Cons**: The emailed link becomes a login credential for 24 hours. Anyone who can read the inbox, or a forwarded email, gets a session without the password.
*   **Reason for Rejection**: Rejected by author: confirmation leads to the login page, so the link proves the inbox and the password still proves the person.

### Alternative J: A lifetime cap of 5 emails per user

*   **Pros**: One counter that never resets. Simple to reason about.
*   **Cons**: A real user whose emails go to spam five times can never confirm, and the app has no admin tool to reset the counter. It also doesn't protect the quota from the likely abuse: 500 new registrations send 500 emails while every counter stays at 1.
*   **Reason for Rejection**: Changed during review with the author's agreement: 5 emails per rolling 24 hours per user, plus a global daily cap (`EMAIL_DAILY_SEND_LIMIT`) that does protect the quota.

### Alternative K: Record the send first, then send, and undo it on failure

*   **Pros**: No database transaction stays open during the Resend call. A second concurrent request fails at once instead of waiting.
*   **Cons**: Needs undo code and its own tests. If the function is killed between recording and undoing, the user gets a cooldown and a cancelled link with no email, which breaks "a failed send starts no cooldown".
*   **Reason for Rejection**: Rejected by author in favour of a row lock held during the send. The rollback leaves the row unchanged on any failure, crashes included, at the cost of one open connection for up to 10 seconds.

### Alternative L: Send the email after the response (FastAPI `BackgroundTasks`)

*   **Pros**: Faster register and resend responses.
*   **Cons**: Vercel may freeze or end the function once the response is sent, so the email can silently never go out. The request also couldn't report `email_sent` or a send failure.
*   **Reason for Rejection**: Rejected: the send runs inside the request, with a 10-second timeout.

### Alternative M: Roll back the new user when the first send fails

*   **Pros**: No `PENDING` user is left waiting for an email that never came.
*   **Cons**: The same address can then register again with a different password, which is the overwrite problem in Alternative F. A Resend outage would also block every sign-up.
*   **Reason for Rejection**: Rejected: keep the user and recover through login and resend, which already exists for `PENDING` users.

### Alternative N: The `resend` Python SDK instead of a plain HTTP call

*   **Pros**: Typed request objects. Resend maintains it.
*   **Cons**: A new dependency and its transitive packages in `uv.lock`, for a single POST request. Python 3.14 support has to be checked.
*   **Reason for Rejection**: Rejected: one HTTP call with `httpx2`, which the backend already pins for its tests, is enough.

### Alternative O: Separate messages for expired, replaced, and unknown links

*   **Pros**: Tells the user exactly what went wrong.
*   **Cons**: The confirm page can't fix any of these cases, because it has no password. All three lead to the same next step: log in and ask for a new email.
*   **Reason for Rejection**: Rejected: follow the common practice of one success message and one generic "invalid or expired" message that points to login.

--------------------------------------------------------------------------------

## Non-Functional Requirements

*   **Security & Privacy**:
    *   Raw tokens exist only in memory and in the email. The database stores only the SHA-256 hash. The token travels in the URL fragment, so it doesn't reach server logs or `Referer` headers.
    *   The "not confirmed" response appears only after the right password, so it reveals nothing to anyone who doesn't already know the password. Wrong passwords keep the existing 401.
    *   Logs carry the user id only. Email addresses, names, passwords, tokens, hashes, links, and the API key are never logged (the console sender in local runs is the single exception, for links).
    *   `RESEND_API_KEY` lives only in Vercel environment variables and the local, uncommitted `backend/.env`.
*   **Performance & Latency**: Register and resend wait for Resend, up to 10 seconds in the worst case and usually under one second. Each send holds one database connection and a row lock for that long. Confirm and login add one indexed lookup each.
*   **Cost**: At most `EMAIL_DAILY_SEND_LIMIT` (80) emails a day, below the free tier's 100.
*   **Rollout & Rollback**: The migration only adds things, and its defaults keep the old backend working. The `EMAIL_CONFIRMATION_REQUIRED` switch turns the feature on and off with no code or schema change. The frontend works with either backend. See Technical Plan, Rollout.

### Future Improvements

*   **Password reset**: A `password_reset` purpose in `user_tokens`. A successful reset marks a `PENDING` user `ACTIVE`, which closes the squatting gap.
*   **CAPTCHA on register**: Raises the cost of scripted sign-ups that use disposable inboxes.
*   **A count of `PENDING` users older than 24 hours**, logged or shown somewhere, to see how many sign-ups never confirm.
*   **A proper email template** with branding.

--------------------------------------------------------------------------------

## Detailed Implementation Plan

Each commit leaves `uv run pytest`, `pnpm test`, `pnpm run lint`, and `pnpm run build` passing and uses one prefix. The plan and todo list go in `tasks/email-confirmation-on-registration/plan.md` and `tasks/email-confirmation-on-registration/todo.md` (gitignored, never committed).

### Commit order

1. `[specs] confirm email addresses on registration`
2. `[tech] add stdout logging to the backend`
3. `[tech] add user status and the user_tokens table`: schema only, no behaviour change.
4. `[tech] add an email sender with Resend and console backends`
5. `[tech] add confirmation service and confirm and resend endpoints`: the service, the two new endpoints, and the register and login changes, gated by `EMAIL_CONFIRMATION_REQUIRED`. The setting defaults to `true` in code, so the tests cover the new behaviour. Production keeps it `false` until rollout step 5. Between commits 5 and 6, local registration through the old UI shows a generic error, because the frontend doesn't yet understand the pending response. Developers who need the old flow in that window set `EMAIL_CONFIRMATION_REQUIRED=false`.
6. `[tech] add the confirm-email page and pending-login UI`
7. `[docs] document email confirmation in AGENTS.md and the API map`: every `AGENTS.md` edit, including `backend/AGENTS.md`, lands here, because the repo allows one prefix per commit and `AGENTS.md` changes are `[docs]`.

### Target Files to Create/Modify

#### 1. `specs/email-confirmation-on-registration.md` (Create), commit 1

*   **Type / Scope**: Spec.
*   **Proposed Changes**: Problem (open sign-up is a goal), states and transitions, the data model, the endpoint and error table, link outcomes, configuration, logging privacy rule, the rule that every path that issues a JWT must check `status`, the rule that auth endpoints stay under `/auth/`, migration and existing data, frontend states, tests, the rollout runbook, and out-of-scope items and accepted risks. It is condensed from this design.

#### 2. `backend/app/core/logging.py` (Create), commit 2

*   **Type / Scope**: Python module.
*   **Proposed Changes**:
    *   `configure_logging(level: str) -> None` adds one `StreamHandler(sys.stdout)` named `balance-stdout` to the root logger, with the format `%(asctime)s %(levelname)s %(name)s %(message)s`, and sets the root level. If a handler with that name already exists, it adds nothing.
    *   `log_event(logger, event, level=logging.INFO, **fields)` writes `event key=value …` on one line, with keys sorted so tests can compare lines. A value that contains a space, a quote, or a newline is written with `repr()`, so one event is always one line.

#### 3. `backend/app/core/config.py` (Modify), commits 2 and 4

*   **Type / Scope**: Settings.
*   **Proposed Changes**:
    *   Commit 2 adds `log_level: str = "INFO"`.
    *   Commit 4 adds `email_backend: Literal["console", "resend"] = "console"`, `resend_api_key: str = ""`, `email_from: str = "Balance <onboarding@resend.dev>"`, `frontend_base_url: str = "http://localhost:5173"` (trailing `/` removed by a validator), `email_daily_send_limit: int = 80`, and `email_confirmation_required: bool = True`.
    *   Commit 4 also adds a `model_validator` that raises at startup when `email_backend == "resend"` and `resend_api_key` is empty.

#### 4. `backend/app/main.py` (Modify), commit 2

*   **Type / Scope**: App entry point.
*   **Proposed Changes**: Call `configure_logging(settings.log_level)` before `FastAPI(...)` is created.

#### 5. `backend/tests/test_logging.py` (Create), commit 2

*   **Type / Scope**: Unit test.
*   **Proposed Changes**: `log_event` writes `event a=1 b=x` with sorted keys, and a value with a space or newline stays on one line. Calling `configure_logging` twice leaves exactly one root handler named `balance-stdout`; pytest's own capture handlers are ignored by filtering on that name. Tests call `caplog.set_level(logging.INFO)`.

#### 6. `backend/AGENTS.md` (Modify), commit 7

*   **Type / Scope**: Service docs (`[docs]` commit).
*   **Proposed Changes**:
    *   A Logging section: use `log_event`, and the privacy rule (log `user_id`, never emails, names, passwords, tokens, hashes, links, or keys, and never provider response bodies).
    *   An Email confirmation section: the service and sender modules, the default `FakeEmailSender` in tests, `EMAIL_CONFIRMATION_REQUIRED`, and the rule that every path that issues a JWT checks `users.status`.
    *   The Layout block lists `core/logging.py`, `services/email_sender.py` and `services/email_confirmation.py`.
    *   Line 48 no longer describes `httpx2` as test-only: it is now also the runtime client for Resend.

#### 7. `backend/alembic/versions/20261130_0006_user_status_and_tokens.py` (Create), commit 3

*   **Type / Scope**: Alembic migration. `revision = "20261130_0006"`, `down_revision = "20260219_0005"`.
*   **Proposed Changes**:
    *   **Upgrade:**
        *   Add `users.status` `String(16)` NOT NULL with `server_default='ACTIVE'`, which fills every existing row. Add the CHECK constraint `ck_users_status`.
        *   Create `user_tokens` with the columns from the Technical Plan, the unique constraint `uq_user_tokens_user_purpose`, the unique index `ix_user_tokens_token_hash`, the CHECK `ck_user_tokens_purpose`, the FK `fk_user_tokens_user_id_users` with `ondelete="CASCADE"`, `server_default='0'` on `send_count`, and `server_default=now()` on `created_at`.
    *   **Downgrade:** drop `user_tokens`, then the constraint and the column.

#### 8. `backend/app/models/user.py` (Modify), commit 3

*   **Type / Scope**: SQLAlchemy model.
*   **Proposed Changes**:
    *   Add `status: Mapped[str]` with `default="ACTIVE"`, `server_default="ACTIVE"`, and `CheckConstraint("status IN ('PENDING', 'ACTIVE')", name="ck_users_status")` in `__table_args__`, so `create_all` and the migration agree. The Python default sets `ACTIVE` at insert; the server default covers the migration, `create_all`, and raw SQL. Code must not read `status` on an unflushed `User`.
    *   Add module constants `USER_STATUS_PENDING = "PENDING"` and `USER_STATUS_ACTIVE = "ACTIVE"`.
    *   Add the relationship `tokens: Mapped[list["UserToken"]]` with `back_populates="user"` and `cascade="all, delete-orphan"`.

#### 9. `backend/app/models/user_token.py` (Create), commit 3

*   **Type / Scope**: SQLAlchemy model.
*   **Proposed Changes**: `UserToken` mapped to `user_tokens`, matching the migration exactly, with the constant `PURPOSE_EMAIL_CONFIRMATION = "email_confirmation"`. It uses the same constraint and index names as the migration, `token_hash` with `unique=True, index=True`, and `user: Mapped["User"]` with `back_populates="tokens"`. Datetime columns use `DateTime(timezone=True)`.

#### 10. `backend/app/models/__init__.py` (Modify), commit 3

*   **Type / Scope**: Model registry.
*   **Proposed Changes**: Import and export `UserToken`, so `create_all` in the tests builds the table.

#### 11. `backend/alembic/env.py` (Modify), commit 3

*   **Type / Scope**: Alembic config.
*   **Proposed Changes**: Add `user_token` to the model import on line 8. This is for consistency only: importing `app.models` already registers every model through `__init__.py`.

#### 12. `backend/tests/conftest.py` (Modify), commits 3 and 5

*   **Type / Scope**: Test fixtures.
*   **Proposed Changes**:
    *   Commit 3 adds `user_tokens` to the TRUNCATE list on line 54.
    *   Commit 5 adds:
        *   `FakeClock`, defined in `conftest.py`: `__call__() -> datetime`, `set(dt)`, and `advance(td)`. It starts at `2026-11-30T17:00:00Z`.
        *   `FakeEmailSender`, defined in `conftest.py`: `messages: list[SentMessage]` (each with `to`, `subject`, `text`, `link`), `fail: EmailSendError | None` (raised by `send` when set), and an optional `block: tuple[threading.Event, threading.Event] | None`. When `block` is set, `send` sets the first event ("entered"), then waits on the second ("release") with a 10 s timeout.
        *   `clock` and `fake_sender` are standalone function-scoped fixtures that return a `FakeClock` and a `FakeEmailSender`. Service tests (item 20) use them directly.
        *   The `client` fixture depends on both and sets `app.dependency_overrides[get_clock] = lambda: clock` and `app.dependency_overrides[get_email_sender] = lambda: fake_sender`, so no API test can reach the real sender. `dependency_overrides.clear()` at teardown stays.
        *   An autouse fixture calls `monkeypatch.setattr(settings, ...)` on `app.core.config.settings` to pin `email_backend="console"`, `email_confirmation_required=True`, and `email_daily_send_limit=80`. Handlers read settings at call time, so a test that needs another value calls `monkeypatch.setattr(settings, "<name>", <value>)` itself. `monkeypatch` restores everything afterwards, so a developer's `backend/.env` never leaks into tests.

#### 13. `backend/pyproject.toml` and `backend/uv.lock` (Modify), commit 4

*   **Type / Scope**: Dependencies.
*   **Proposed Changes**: Move `httpx2==2.16.2` from the `dev` group into `dependencies` with `uv remove --dev httpx2 && uv add httpx2==2.16.2` (`backend/AGENTS.md` prefers `uv add`), which also updates `uv.lock`. Commit both files together. The classifier doesn't use `httpx2`, so there is no shared pin to keep in step.

#### 14. `backend/app/services/email_sender.py` (Create), commit 4

*   **Type / Scope**: Service module.
*   **Proposed Changes**:
    *   `class EmailSendError(Exception)` with a `reason` (`timeout`, `http_<status>`, `connection`) and an optional Resend error `name`.
    *   `class EmailSender(Protocol)` with `send(to: str, subject: str, text: str, html: str, link: str) -> str | None`, which returns the message id.
    *   `ResendEmailSender(api_key, from_address, client=None)`: `POST https://api.resend.com/emails` with JSON `{from, to: [to], subject, text, html}`, a `Bearer` header, and `httpx2.Timeout(10.0)`. It ignores `link`, which is already in `text` and `html`.
        *   A 2xx response returns `id` from the JSON. A 2xx body that isn't JSON or has no `id` returns `None`, and the caller logs `message_id=None`.
        *   A non-2xx response, a timeout, or an `HTTPError` becomes `EmailSendError`. The error `name` is read from the JSON body when there is one, and is `None` otherwise.
        *   The `client` parameter lets tests pass an `httpx2.Client` with a mock transport.
    *   `ConsoleEmailSender`: logs exactly `email.console link=<url>`, with no address, name, subject or body, and returns `None`. Its docstring states it must never run in production.
    *   `build_email_sender(settings) -> EmailSender`.

#### 15. `backend/app/api/deps.py` (Modify), commit 5

*   **Type / Scope**: FastAPI dependencies.
*   **Proposed Changes**:
    *   `get_email_sender()` returns `build_email_sender(settings)`, cached per process.
    *   `get_clock()` returns a callable that gives `datetime.now(timezone.utc)`.
    *   Both are overridable in tests.

#### 16. `backend/tests/test_email_sender.py` (Create), commit 4

*   **Type / Scope**: Unit test, no database.
*   **Proposed Changes**: Uses an `httpx2` mock transport.
    *   The Resend request has the right URL, header, and JSON, and the `id` comes back.
    *   A 422 or 500 raises `EmailSendError` with `http_<status>`.
    *   A timeout raises `EmailSendError("timeout")`.
    *   The console sender logs `email.console link=<url>` and neither the user's name nor the address (checked with `caplog.set_level(logging.INFO)`).
    *   `build_email_sender` picks the right class.
    *   The settings validator rejects `resend` with an empty key.

#### 17. `backend/app/services/email_confirmation.py` (Create), commit 5

*   **Type / Scope**: Service module holding all confirmation logic.
*   **Proposed Changes**:
    *   Constants: `TOKEN_TTL = 24h`, `RESEND_COOLDOWN = 20min`, `MAX_SENDS_PER_WINDOW = 5`, `SEND_WINDOW = 24h`.
    *   Result types, as frozen dataclasses: `Sent(last_sent_at)`, `Cooldown(last_sent_at, available_at)`, `UserCap(available_at)`, `SendFailed(reason)`, `AlreadyConfirmed`, `Confirmed`, `Invalid`. `SendFailed.reason` is `daily_cap`, `provider_error`, or `no_token_row`.
    *   `hash_token(raw) -> str`, `new_token() -> str`, and `to_utc_z(dt) -> str | None`. `to_utc_z` converts to UTC and formats `%Y-%m-%dT%H:%M:%SZ`, and returns `None` for `None`. Every datetime that leaves the API goes through it, including those inside `HTTPException.detail`: FastAPI's `http_exception_handler` passes `detail` to `json.dumps` without `jsonable_encoder`, so a raw `datetime` there turns the response into a 500.
    *   The email: subject "Confirm your email for Balance", plain-text body with the greeting, the link, "This link expires in 24 hours.", and "If you didn't create an account, ignore this email.", plus the same in minimal HTML.
    *   `create_pending_user(db, name, email, password_hash) -> User`: inserts the user as `PENDING` and an empty `user_tokens` row in one commit.
    *   `send_confirmation(db, user, sender, now, daily_limit, frontend_base_url) -> Sent | Cooldown | UserCap | SendFailed`, the locked algorithm from the Technical Plan:
        *   It locks the row with `select(...).with_for_update()`.
        *   It builds the link `{frontend_base_url}/confirm-email#token=<raw>` and passes it to `sender.send(..., link=link)`.
        *   If no `user_tokens` row exists for the user, it returns `SendFailed("no_token_row")`. An `EmailSendError` becomes `SendFailed("provider_error")`.
        *   Logging: `email.send outcome=sent` at INFO. `email.send outcome=failed` (with `reason=provider_error` plus `EmailSendError.reason`, or `reason=no_token_row`) and `email.send outcome=daily_cap` at WARNING. `email.resend_refused reason=cooldown|user_cap` at INFO.
    *   `confirm(db, raw_token, now) -> Confirmed | AlreadyConfirmed | Invalid`: the locked algorithm from the Technical Plan. An empty token, or one longer than 128 characters, returns `Invalid` before hashing. It logs `email.confirm`.
    *   `confirmation_status(db, user, now) -> (last_sent_at, resend_available_at)`, used by the login refusal:
        *   If nothing was ever sent, both are `None`, meaning the user can ask now.
        *   Otherwise `resend_available_at` is `last_sent_at + RESEND_COOLDOWN`. If `send_count >= MAX_SENDS_PER_WINDOW` and the window is still open, it is the later of that and `send_window_started_at + SEND_WINDOW`.
        *   A value in the past is returned as is.
        *   `resend_available_at` is informational in the login 403. The UI does not read it: the not-confirmed view shows only `last_sent_at`, and timing limits are reported by the resend endpoint's 429.

#### 18. `backend/app/schemas/auth.py` (Modify), commit 5

*   **Type / Scope**: Pydantic schemas.
*   **Proposed Changes**: Add these. `RegisterRequest`, `LoginRequest`, and `TokenResponse` don't change.
    *   `RegisterResponse {id, name, email, status: Literal["PENDING", "ACTIVE"], email_sent: bool}`
    *   `ResendConfirmationRequest {email: EmailStr, password: str}`
    *   `ResendConfirmationResponse {status: Literal["sent", "already_confirmed"], last_sent_at: datetime | None}`
    *   `ConfirmEmailRequest {token: str}`, with no length limit, so every bad token gets the same 400 `TOKEN_INVALID` from `confirm()` and never a 422
    *   `ConfirmEmailResponse {status: Literal["confirmed", "already_confirmed"]}`

    Datetime fields are serialised with `to_utc_z`, through a field serializer, so they end in `Z`.

#### 19. `backend/app/api/auth.py` (Modify), commit 5

*   **Type / Scope**: HTTP handlers, kept thin.
*   **Proposed Changes**:
    *   Dependencies per handler: `register` and `resend_confirmation` take `Depends(get_clock)` and `Depends(get_email_sender)`. `login` and `confirm_email` take `Depends(get_clock)`. Each handler lowercases the email, as today.
    *   A shared `_authenticate(db, email, password) -> User`, extracted from today's `login` (`auth.py:29-31`), raises the 401 `"Invalid credentials"`. Login and resend both use it, so their 401 paths are identical.
    *   **`register`**:
        *   `status_code=201` and `response_model=RegisterResponse`.
        *   The duplicate-email check stays first and keeps today's 400.
        *   With `EMAIL_CONFIRMATION_REQUIRED` on: `create_pending_user`, then `send_confirmation`, and `email_sent = isinstance(result, Sent)`.
        *   With it off: create the user `ACTIVE` as today and return `status="ACTIVE", email_sent=False`.
    *   **`login`**: after `_authenticate`, if `EMAIL_CONFIRMATION_REQUIRED` is on and `user.status == PENDING`, log `auth.login_refused` and raise 403 with `detail={code: "EMAIL_NOT_CONFIRMED", last_sent_at, resend_available_at}`.
    *   **New `resend_confirmation`**:
        *   Call `_authenticate`.
        *   If the user is `ACTIVE` or `EMAIL_CONFIRMATION_REQUIRED` is false, return 200 `already_confirmed` and send no email.
        *   Otherwise call `send_confirmation` and map the result to 200, 429 `RESEND_COOLDOWN`, 429 `RESEND_DAILY_LIMIT`, or 503 `EMAIL_SEND_FAILED`.
    *   **New `confirm_email`**: call `confirm` and map the result to 200 `confirmed`, 200 `already_confirmed`, or 400 `TOKEN_INVALID`.
    *   A helper `_error(status, code, **fields)` builds the `HTTPException` with an object `detail`, passing every datetime field through `to_utc_z`.

#### 20. `backend/tests/test_email_confirmation.py` (Create), commit 5

*   **Type / Scope**: Service tests against the test Postgres, with `fake_sender` and `clock`.
*   **Proposed Changes**:
    *   **Sending:**
        *   The first send stores the hash, not the raw token; the stored hash equals `hash_token` of the token in the fake email.
        *   A send 19 min 59 s after the last one returns `Cooldown`; exactly 20 min after, it returns `Sent`.
        *   The sixth send within 24 hours returns `UserCap`, and the window resets after 24 hours.
        *   The global cap returns `SendFailed("daily_cap")` and leaves the row unchanged.
        *   A sender failure leaves the row unchanged, and an earlier token still confirms.
        *   A user with no `user_tokens` row gets `SendFailed("no_token_row")`.
    *   **`confirmation_status`:** nothing ever sent gives `(None, None)`; inside the cooldown, `last_sent_at + 20 min`; at the user cap, `send_window_started_at + 24 h`; after both pass, a time in the past.
    *   **Confirming:**
        *   A new send makes the earlier token `Invalid`.
        *   Confirming flips the user to `ACTIVE`; confirming again returns `AlreadyConfirmed`.
        *   A token exactly 24 h after its send is `Invalid`.
        *   An empty token and a 200-character token are `Invalid`.
    *   **Concurrency:**
        *   Two threads call `send_confirmation` for one user, each with its own session from `sessionmaker(bind=engine)`.
        *   Thread A uses a `FakeEmailSender` with `block=(entered, release)`. Thread B uses a plain `FakeEmailSender`. Each thread loads its own `User` by id in its own session.
        *   Start A and wait for `entered` (10 s timeout), so A holds the row lock. Then start B.
        *   Assert that B is still alive after 0.5 s, which is consistent with it waiting on the row lock. Then set `release`.
        *   Both threads are joined with a 10 s timeout, and both sessions are closed before the teardown `TRUNCATE`.
        *   Expect exactly one `Sent`, one `Cooldown`, and one recorded email.
    *   **Privacy:** with `caplog.set_level(logging.INFO)`, no log line contains the email address, the user's name, or the raw token.

#### 21. `backend/tests/test_email_confirmation_api.py` (Create), commit 5

*   **Type / Scope**: API tests, following the pattern of `test_transaction_update.py`. They reuse the `register` and `login` helpers from `test_auth_api.py:8-13`, moved into `conftest.py`.
*   **Proposed Changes**: Error cases assert the full JSON body, including the `detail` object.
    *   **Register:** returns 201 `PENDING` with `email_sent: true`. With a failing sender, still 201 and `email_sent: false`.
    *   **Duplicate email (CUJ 8):** register a `PENDING` user and an `ACTIVE` user, then register each email again. Both get 400 `"Email already registered"`, and `fake_sender` records no new message.
    *   **Login:** a `PENDING` user with the wrong password gets 401; with the right password, 403 `EMAIL_NOT_CONFIRMED`, with times ending in `Z`.
    *   **Resend:**
        *   wrong password → 401
        *   inside the cooldown → 429 `RESEND_COOLDOWN`, with `Z` times
        *   after the cap → 429 `RESEND_DAILY_LIMIT`
        *   success → 200 `sent` with `last_sent_at` ending in `Z`
        *   an `ACTIVE` user → `already_confirmed` and no email
        *   a sender failure → 503
    *   **Confirm:** returns 200, then `already_confirmed`. A malformed token, a 200-character token, an expired token, and a replaced token each get 400 `TOKEN_INVALID`, never 422.
    *   **Full flow:** confirm, then login gets 200.
    *   **`EMAIL_CONFIRMATION_REQUIRED` off:** register creates `ACTIVE` and sends no email, and an existing `PENDING` user can log in.

#### 22. `backend/tests/test_auth_api.py` (Modify), commit 5

*   **Type / Scope**: API tests.
*   **Proposed Changes**: Tests that register and then log in set the user `ACTIVE` through the `db` fixture after register, and commit, before logging in.
    *   `test_register_then_login` (lines 16-24): also expects 201 and the body `{id, name, email, status: "PENDING", email_sent: true}`.
    *   `test_register_with_a_72_byte_password_is_accepted` (lines 32-34): expects 201 from register (line 33), then sets the user `ACTIVE` before its login.
    *   The other four tests don't change. The `register` and `login` helpers (lines 8-13) move to `conftest.py`. The duplicate-email test is new, in item 21.

#### 23. `backend/.env.example` (Modify), commits 2 and 4

*   **Type / Scope**: Config example.
*   **Proposed Changes**: Add `LOG_LEVEL=INFO`, `EMAIL_BACKEND=console`, `RESEND_API_KEY=`, `EMAIL_FROM=Balance <onboarding@resend.dev>`, `FRONTEND_BASE_URL=http://localhost:5173`, `EMAIL_DAILY_SEND_LIMIT=80`, and `EMAIL_CONFIRMATION_REQUIRED=true`. Each gets a one-line comment, and the key comment says never to commit a real key.

#### 24. `frontend/src/types/index.ts` (Modify), commit 6

*   **Type / Scope**: Shared types.
*   **Proposed Changes**: Add `UserStatus = "PENDING" | "ACTIVE"`, `RegisterResponse = { id: number; name: string; email: string; status?: UserStatus; email_sent?: boolean }`, and `ResendConfirmationResponse = { status: "sent" | "already_confirmed"; last_sent_at?: string | null }`. `status` is optional so an old backend's response still type-checks.

#### 25. `frontend/src/lib/local-time.ts` (Create), commit 6

*   **Type / Scope**: Helper.
*   **Proposed Changes**: `formatLocalTime(isoUtc: string, { now = new Date(), timeZone }: { now?: Date; timeZone?: string } = {}): string`.
    *   It uses `Intl.DateTimeFormat("en-US", { hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone })`, so the output is `14:05`, matching the existing formatters that pin `en-US`.
    *   When the local day differs from `now`'s, it adds `month: "short", day: "numeric"`, for example `Dec 1, 14:05`. The day is compared by formatting both dates' parts in the same `timeZone`.
    *   `timeZone` is `undefined` in the app, meaning the browser's zone. Tests pass it explicitly.

#### 26. `frontend/src/lib/auth-errors.ts` (Modify), commit 6

*   **Type / Scope**: Error mapping.
*   **Proposed Changes**:
    *   `getAuthError(error)` returns `{ code, lastSentAt, resendAvailableAt } | null` when `detail` is an object with a known `code`.
    *   An exported `AUTH_MESSAGES` object holds every user-facing string. `getAuthErrorMessage` and `LoginPage` read from it, and tests assert against it. Static texts are strings. Texts with values are functions that take the raw values (ISO UTC strings for times) and call `formatLocalTime` themselves. `{…}` below marks where a value goes:
        *   `checkInbox(email)`: "Check your inbox at {email}. The link expires in 24 hours."
        *   `emailNotSent`: "Your account was created, but we couldn't send the confirmation email. Log in in a few minutes to get one."
        *   `notConfirmed(lastSentAt)`: with a time, "Your email is not confirmed yet. We sent the last confirmation email at {formatLocalTime(lastSentAt)}."; with `null`, "Your email is not confirmed yet."
        *   `resendSent(lastSentAt)`: "We sent a new confirmation email at {formatLocalTime(lastSentAt)}. Check your inbox."
        *   `resendCooldown(lastSentAt, availableAt)`: "We sent the last email at {formatLocalTime(lastSentAt)}. You can ask for a new one after {formatLocalTime(availableAt)}."
        *   `resendUserCap(availableAt)`: "You've asked for too many emails. Try again after {formatLocalTime(availableAt)}."
        *   `sendFailed`: "We couldn't send the email right now. Try again in a few minutes."
        *   `confirmedNotice`: "Your email is confirmed. Log in to continue."
        *   `invalidLinkNotice`: "This confirmation link is invalid or has expired. Log in to get a new one."
        *   `duplicateEmail`: "Email already registered. If you haven't confirmed it yet, log in to get a new link."
        *   `resendButton`: "Send a new confirmation email"
        *   `backToLogin`: "Back to log in"
    *   The 401, network, and plain-string paths of `getAuthErrorMessage` don't change, so `auth-errors.test.ts:34-38` ("Email already registered") still passes.

#### 27. `frontend/src/contexts/AuthContext.tsx` (Modify), commit 6

*   **Type / Scope**: Auth state.
*   **Proposed Changes**:
    *   `register` returns `Promise<RegisterResponse>`. It calls `login` only when `status` is missing or `"ACTIVE"`.
    *   Add `resendConfirmation(email, password): Promise<ResendConfirmationResponse>` and `confirmEmail(token): Promise<"confirmed" | "already_confirmed">`.
    *   Update `AuthContextType`.

#### 28. `frontend/src/pages/LoginPage.tsx` (Modify), commit 6

*   **Type / Scope**: Page.
*   **Proposed Changes**:
    *   Add a `view` state: `form`, `checkInbox`, or `notConfirmed`. The `checkInbox` and `notConfirmed` views have a link-variant `AUTH_MESSAGES.backToLogin` button that sets `view = "form"` and clears the error.
    *   `useLocation` and the notice-clearing effect sit above the existing `if (user) return <Navigate/>` (`LoginPage.tsx:23`), to respect the rules of hooks.
    *   A pending registration goes to `checkInbox` and doesn't navigate.
    *   A 403 `EMAIL_NOT_CONFIRMED` on login goes to `notConfirmed`, keeping email and password in state.
    *   The resend button calls `resendConfirmation` and shows the sent, cooldown, cap, or send-failed text from `AUTH_MESSAGES`. It is disabled only while a request is in flight. Inside the cooldown, a click gets the 429 and shows the cooldown text, so no timer is needed.
    *   If resend returns `already_confirmed`, the page calls `login(email, password)` with the held credentials and navigates to `/`.
    *   A notice banner reads `location.state.notice` (`confirmed` or `invalidLink`) from the confirm page, then calls `navigate(".", { replace: true, state: null })`, so a refresh doesn't show it again.
    *   In register mode, on a 400 whose `detail === "Email already registered"`, the page shows `AUTH_MESSAGES.duplicateEmail` instead of the `getAuthErrorMessage` result.
    *   Uses only existing shadcn primitives (`Card`, `Button`, `Field`).

#### 29. `frontend/src/pages/ConfirmEmailPage.tsx` (Create), commit 6

*   **Type / Scope**: Page.
*   **Proposed Changes**:
    *   On mount, read `token` from `useLocation().hash` (`#token=<raw>`), then call `navigate({ hash: "" }, { replace: true })` to drop it before posting.
    *   A `useRef` guard stops StrictMode's double effect from posting twice (`main.tsx` uses `StrictMode`).
    *   Call `confirmEmail`, then `navigate("/login", { replace: true, state: { notice } })`.
    *   Show a "Confirming your email…" card while waiting.
    *   No token, an empty `#token=`, or any 4xx response gives the notice `invalidLink`. A network error shows `NETWORK_ERROR_MESSAGE`, and any other error (including a 5xx) shows `GENERIC_ERROR_MESSAGE`, both from `auth-errors.ts`, with a link to `/login`.

#### 30. `frontend/src/App.tsx` (Modify), commit 6

*   **Type / Scope**: Routes.
*   **Proposed Changes**: Add `<Route path="/confirm-email" element={<ConfirmEmailPage />} />` next to `/login`, outside `ProtectedRoute`.

#### 31. `frontend/tests/LoginPage.test.tsx` (Modify), commit 6

*   **Type / Scope**: Vitest page test.
*   **Proposed Changes**:
    *   The `vi.mock("@/contexts/AuthContext")` stub (lines 17-25) gains `resendConfirmation` and `confirmEmail`. The `beforeEach` default for `register` (line 50) becomes `mockResolvedValue({ id: 1, name: "Ana Souza", email: "ana@example.com" })`, with no `status`.
    *   The `httpError(status, data)` helper, now duplicated in this file (lines 28-29) and `auth-errors.test.ts` (lines 13-21), moves to `frontend/tests/httpError.ts`, and both files import it.
    *   Replace the auto-login-after-register test on lines 97-105 with: a pending registration shows the check-inbox text and doesn't navigate. Add a case where `email_sent: false` shows the CUJ 6 text.
    *   A register response with no `status` navigates to `/`, for compatibility with the old backend.
    *   A 403 shows the "not confirmed" view with the resend button.
    *   Resend success, 429 cooldown (asserting both formatted times), 429 cap, and 503 each show their `AUTH_MESSAGES` text.
    *   "Back to log in" returns from `checkInbox` and from `notConfirmed` to the form.
    *   Resend `already_confirmed` calls `login` with the held email and password and navigates to `/`.
    *   The confirmed and invalid-link notices render.
    *   Extend the existing duplicate-email test (line 107) to assert `AUTH_MESSAGES.duplicateEmail`.

#### 32. `frontend/tests/ConfirmEmailPage.test.tsx` (Create), commit 6

*   **Type / Scope**: Vitest page test.
*   **Proposed Changes**:
    *   Tests mock `@/contexts/AuthContext` with a `confirmEmail` `vi.fn`, as `LoginPage.test.tsx:11-25` does.
    *   They render `renderWithProviders(<StrictMode><Routes>…</Routes></StrictMode>, { route: "/confirm-email#token=abc" })`, with a route for `/confirm-email` and a route for `/login` that renders the location's state. `render.tsx` doesn't change.
    *   With a token, `confirmEmail` is called exactly once with `"abc"`, and the final location is `/login` with notice `confirmed`.
    *   `already_confirmed` gives the same notice.
    *   A 400 gives `invalidLink`. No token and an empty `#token=` give `invalidLink` without calling `confirmEmail`.
    *   A 500 shows `GENERIC_ERROR_MESSAGE` with a link to `/login`.

#### 33. `frontend/tests/auth-errors.test.ts` (Modify), commit 6

*   **Type / Scope**: Unit test.
*   **Proposed Changes**: Cover each new code, an unknown object `detail` falling back to the generic message, and 401 still mapping to "Wrong email or password."

#### 34. `frontend/tests/local-time.test.ts` (Create), commit 6

*   **Type / Scope**: Unit test.
*   **Proposed Changes**: Pass `timeZone` explicitly; `TZ` is never changed.
    *   `formatLocalTime("2026-11-30T17:05:00Z", { now: new Date("2026-11-30T18:00:00Z"), timeZone: "America/Sao_Paulo" })` is `14:05`.
    *   The same input with `timeZone: "UTC"` is `17:05`.
    *   `formatLocalTime("2026-12-01T02:30:00Z", { now: new Date("2026-11-30T18:00:00Z"), timeZone: "UTC" })` is `Dec 1, 02:30`.
    *   The same input with `timeZone: "America/Sao_Paulo"` is `23:30`, because it is still the same local day.

#### 35. `frontend/tests/AuthContext.test.tsx` (Modify), commit 6

*   **Type / Scope**: Vitest.
*   **Proposed Changes**: The test's `Probe` (lines 13-21), which exposes only `logout`, is extended to capture the full `useAuth()` value, so tests can call `register`, `resendConfirmation`, and `confirmEmail` directly. `stubAdapter` stubs `/auth/register`, `/auth/login`, `/profile`, `/auth/resend-confirmation`, and `/auth/confirm-email`.
    *   `register` doesn't call `/auth/login` for a `PENDING` response, and does for a response with no `status`.
    *   `resendConfirmation` and `confirmEmail` post to their routes and return the response.

#### 36. `frontend/AGENTS.md` (Modify), commit 7

*   **Type / Scope**: Docs.
*   **Proposed Changes**: In the Auth section, add the pending and resend views, `/confirm-email` as a second public route, `getAuthError` codes and the `AUTH_MESSAGES` catalogue, `local-time` in the `lib/` line of the Layout block and in "Money and dates", and the rule that auth endpoints stay under `/auth/` so the interceptor ignores them.

#### 37. `docs/api-map.md` (Modify), commit 7

*   **Type / Scope**: Docs.
*   **Proposed Changes**:
    *   Line 5: add `POST /auth/resend-confirmation` and `POST /auth/confirm-email` to the routes that need no token.
    *   Auth table: register now returns 201 and logs in only when `ACTIVE`; login can return 403; add rows for the two new routes with their callers (`LoginPage` via `AuthContext.resendConfirmation`, `ConfirmEmailPage` via `AuthContext.confirmEmail`).

#### 38. `AGENTS.md` (Modify), commit 7

*   **Type / Scope**: Root docs.
*   **Proposed Changes**:
    *   Frontend routes: add `/confirm-email` as a second public route.
    *   Domain tables: add `users.status` and `user_tokens`.
    *   Backend: a line on email confirmation and `EMAIL_CONFIRMATION_REQUIRED`.
    *   Environment: the new `backend/.env.example` variables, and the note that compose and local runs use the console sender.

#### 39. `README.md` (Modify), commit 7

*   **Type / Scope**: Docs.
*   **Proposed Changes**: Next to the demo login on line 34, say that the demo user is already confirmed. Say that new local registrations print the confirmation link in `kiri logs balance-api`, because `EMAIL_BACKEND=console` is the default.

**Not changed, with reasons**: `backend/app/scripts/seed.py` (the column default keeps the demo user `ACTIVE`), `compose.yml` (the setting defaults already pick the console sender and `localhost:5173`), `frontend/vercel.json` (every path already serves `index.html`), `frontend/src/api/session.ts` (the new routes are under `/auth/`), and everything under `classifier/` (`PENDING` users never get a JWT).

### Verification Plan

*   **Compilation/Build**: `cd frontend && pnpm run build`.
*   **Unit and API Tests**: `cd backend && uv run pytest` against the compose Postgres (`balance_test`), and `cd frontend && pnpm test`.
*   **Static Analysis & Linting**: `cd frontend && pnpm run lint`.
*   **Migration**: on a scratch database at revision `20260219_0005`, insert users with raw SQL (the new `User` model can't insert into the old schema), then run `uv run alembic upgrade head`. Check that every user is `ACTIVE` and can log in. Then run `uv run alembic downgrade -1` and `uv run alembic upgrade head` again with no errors.
*   **Local end to end**: `kiri compose -f compose.yml up --build`, then:
    *   register, copy the link from `kiri logs balance-api`, confirm, and log in
    *   log in while `PENDING` and check the cooldown message
    *   set `EMAIL_CONFIRMATION_REQUIRED=false` in `backend/.env`, recreate the container with `kiri compose -f compose.yml up -d --force-recreate balance-api` (`--reload` and `restart` don't reread `.env`), and check that the pending user can log in
*   **Production smoke test** (rollout step 5): register a real address, receive the email from the verified domain, and confirm. Check the Vercel runtime logs for `email.send outcome=sent` with a `message_id` and no email address.

--------------------------------------------------------------------------------

*Drafted with EGM*

# 02. User Auth

**Goal:** registration, JWT authentication with rotation and blacklist, account lockout, the permission-code model, and Redis-backed throttles with per-IP limits.

**Depends on:** 01
**Branch:** `feature/accounts`

## Subtasks

- [x] 2.1 Create the `accounts` app with the custom `User` (migrations `0001` and `0002`) and set `AUTH_USER_MODEL`. Fields: `role` (`ADMIN`, `CUSTOMER`), `failed_login_count`, `failed_login_at`, `locked_until`. Make email unique.
- [x] 2.2 `RegisterSerializer`: username, email, password (minimum 12 characters, Django validators). Ignore `role`. Reject a duplicate email (case-insensitive).
- [x] 2.3 Register view: creates a `CUSTOMER` and returns 201 with `{id, username, email}`. The customer can log in and use customer endpoints at once.
- [x] 2.4 Login view using a `LoginSerializer` on top of `TokenObtainPairSerializer`: check the lock first, then the password.
- [x] 2.5 `accounts/lockout.py`: `record_failure`, `record_success`, `is_locked`. The lock state is stored in the database.
- [x] 2.6 Refresh rotation and blacklist. `POST /auth/token/blacklist/` for logout.
- [x] 2.7 `accounts/permissions.py`: `Code` enum, `ROLE_BUNDLES`, `has_codes()`, `HasCodes` permission class with default deny.
- [x] 2.8 `common/throttles.py`: `SafeThrottleMixin` (Redis failure falls back to `local`), `SafeIPThrottle`, `SafeUserThrottle`, `LoginThrottle`, `RegisterThrottle`. IP-based limits key on `REMOTE_ADDR`; `X-Forwarded-For` is not trusted.
- [x] 2.9 `GET` and `PATCH /auth/me/`. `role`, `email`, and lock fields are read-only.
- [x] 2.10 Route declaration test (base version). It expands in task 07.
- [x] 2.11 Postman: `Health`, `Auth`, and `Auth error cases` folders. Login and Refresh tests store the tokens.

## Acceptance

- Register, login, and read `/auth/me/` work end to end.
- Five failed logins from different IPs lock the account. The lock expires.
- A refresh token cannot be reused after rotation.

## Test cases

| ID | Layer | Case | Expected |
|---|---|---|---|
| T2-01 | api | Register with `"role": "ADMIN"` in the body | 201, stored role is `CUSTOMER` |
| T2-02 | api | Register with an 11-character password | 400, `validation_error` |
| T2-03 | api | Register with a common password (`password1234`) | 400, validator message |
| T2-04 | api | Register with an existing email, in any letter case | 400 with `email` in the error details; no new user |
| T2-05 | api | Register with valid data | 201 with `id`, `username`, `email`; no password in the body |
| T2-11 | api | Login with the correct password | 200, `access` and `refresh` returned |
| T2-12 | api | Login with an unknown username, compared with a wrong password | Identical status and body |
| T2-13 | service | Five failures from five different IPs, then the correct password | 401 while locked |
| T2-14 | service | Login after 16 minutes (time-machine) | 200; counter reset |
| T2-15 | service | Four failures, one success, then four failures | Account not locked (counter reset by success) |
| T2-16 | api | Use a refresh token twice (rotation) | Second use returns 401 |
| T2-17 | api | Refresh after logout | 401 |
| T2-18 | api | Expired access token on `/auth/me/` | 401 |
| T2-19 | api | Newly registered customer on a stub endpoint that needs `orders.place` | 200 |
| T2-20 | api | `PATCH /auth/me/` with `role` and `email` | Fields unchanged |
| T2-21 | unit | Parametrised over every code: customer bundle | Admin-only codes absent |
| T2-22 | api | 301 requests from one IP in one minute (`ip` scope) | 301st returns 429 |
| T2-23 | api | Sixth login from one IP in one minute, with valid credentials | 429 |
| T2-25 | api | Peer sends a spoofed `X-Forwarded-For` | Counted against the real peer, not the spoofed address |
| T2-26 | service | Redis cache raises `ConnectionError` | Request allowed; error logged with scope |

## Notes

- All 33 suite tests pass (`python manage.py test --settings=config.settings.test`). T2-01 to T2-26 are in `accounts/tests/`.
- Manual check still open: a live Redis outage.
- `role` is set to `ADMIN` for superusers on save. `email` is read-only in `/auth/me/`.
- Postman run (newman, live dev server): 12 requests, 22 assertions, 0 failed.
- Known limits: a taken username or email reveals itself on register (uniqueness errors). Lock counts are approximate under heavy concurrency.
- Migration 0002 adds a unique `email`. If a dev database has users with blank emails, reset it.

## Review checklist

- [x] Password hashing uses Django's default hasher, or Argon2 if chosen.
- [x] Lock and wrong-password responses are identical.
- [x] Tokens and passwords never appear in logs.
- [x] `role` cannot be set through any API.

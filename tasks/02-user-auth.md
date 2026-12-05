# 02. User Auth

**Goal:** registration, email verification, JWT authentication with rotation and blacklist, account lockout, the permission-code model, and Redis-backed throttles with per-IP limits.

**Depends on:** 01
**Branch:** `feature/accounts`

## Subtasks

- [x] 2.1 Extend the `User` stub from task 01 (migration `0002`): `role` (`ADMIN`, `CUSTOMER`, `SERVICE`), `email_verified`, `failed_login_count`, `failed_login_at`, `locked_until`. Make email unique.
- [x] 2.2 `RegisterSerializer`: username, email, password (minimum 12 characters, Django validators). Ignore `role`.
- [x] 2.3 Register view: identical response for new and existing emails. Send a notice email when the address already exists.
- [x] 2.4 `accounts/email.py`: signed verification token (`TimestampSigner`, salt `accounts.email-verify`) and `send_verification_email()`.
- [x] 2.5 `GET /auth/verify-email/` (valid for `EMAIL_VERIFY_HOURS`) and `POST /auth/verify-email/resend/` (returns 202 and is throttled).
- [x] 2.6 Login view using a `LoginSerializer` on top of `TokenObtainPairSerializer`: check the lock first, then the password.
- [x] 2.7 `accounts/lockout.py`: `record_failure`, `record_success`, `is_locked`, and the lock notice email.
- [x] 2.8 Refresh rotation and blacklist. `POST /auth/token/blacklist/` for logout.
- [x] 2.9 `accounts/permissions.py`: `Code` enum, `ROLE_BUNDLES`, `UNVERIFIED_BUNDLE`, `has_codes()`, `HasCodes` permission class with default deny.
- [x] 2.10 `common/throttles.py`: `SafeThrottleMixin` (allowlist bypass for non-auth scopes, Redis failure falls back to `local`), `SafeIPThrottle`, `SafeUserThrottle`, `LoginThrottle`, `RegisterThrottle`, and an email resend throttle.
- [x] 2.11 `GET` and `PATCH /auth/me/`. `role`, `email_verified`, and lock fields are read-only.
- [x] 2.12 Route declaration test (base version). It expands in task 07.
- [x] 2.13 Postman: `Health`, `Auth`, and `Auth error cases` folders. Login and Refresh tests store the tokens.

## Acceptance

- Register, verify, login, and read `/auth/me/` work end to end. The verification email appears in Mailpit.
- Five failed logins from different IPs lock the account. The lock expires.
- A refresh token cannot be reused after rotation.

## Test cases

| ID | Layer | Case | Expected |
|---|---|---|---|
| T2-01 | api | Register with `"role": "ADMIN"` in the body | 201, stored role is `CUSTOMER` |
| T2-02 | api | Register with an 11-character password | 400, `validation_error` |
| T2-03 | api | Register with a common password (`password1234`) | 400, validator message |
| T2-04 | api | Register with an existing email, compared with a new email | Same status and body shape; notice email in outbox; no new user |
| T2-05 | service | Verify with a valid token | `email_verified = True` |
| T2-06 | api | Verify with a tampered token | 400, `invalid_token` |
| T2-07 | api | Verify with a token older than `EMAIL_VERIFY_HOURS` (time-machine) | 400, `invalid_token` |
| T2-08 | api | Verify the same token twice | 200 both times |
| T2-09 | api | Resend for an unverified user, then for a verified user | 202 both times; one email for unverified, none for verified |
| T2-10 | api | Fourth resend within an hour | 429 |
| T2-11 | api | Login with the correct password | 200, `access` and `refresh` returned |
| T2-12 | api | Login with an unknown username, compared with a wrong password | Identical status and body |
| T2-13 | service | Five failures from five different IPs, then the correct password | Lock notice in outbox; 401 while locked |
| T2-14 | service | Login after 16 minutes (time-machine) | 200; counter reset |
| T2-15 | service | Four failures, one success, then four failures | Account not locked (counter reset by success) |
| T2-16 | api | Use a refresh token twice (rotation) | Second use returns 401 |
| T2-17 | api | Refresh after logout | 401 |
| T2-18 | api | Expired access token on `/auth/me/` | 401 |
| T2-19 | api | Unverified customer on a stub endpoint that needs `orders.place` | 403, `email_not_verified` |
| T2-20 | api | `PATCH /auth/me/` with `role` and `email_verified` set to true | Fields unchanged |
| T2-21 | unit | Parametrised over every code: customer and `SERVICE` bundles | Admin-only codes absent from both; `SERVICE` holds exactly its three codes |
| T2-22 | api | 301 requests from one IP in one minute (`ip` scope) | 301st returns 429 |
| T2-23 | api | Sixth login from one IP in one minute, with valid credentials | 429 |
| T2-24 | api | Allowlisted IP, 301 requests | Not throttled by `ip`; login still throttled |
| T2-25 | api | Public peer sends a spoofed `X-Forwarded-For` | Counted against the real peer, not the spoofed address |
| T2-26 | service | Redis cache raises `ConnectionError` | Request allowed; error logged with scope |
| T2-27 | service | Mail server down while the fifth failure locks the account | 401 (not 500); lock applied; error logged |
| T2-28 | api | Mail server down during registration | 201; user created; error logged |

## Notes

- All 43 suite tests pass (`python manage.py test --settings=config.settings.test`). T2-01 to T2-28 are in `accounts/tests/`.
- Manual checks still open: the verification email in Mailpit (needs `docker compose --profile dev up`), and a live Redis outage.
- `role` is set to `ADMIN` for superusers on save. `email` is read-only in `/auth/me/`.
- A mail outage is logged and never fails the request (`accounts/email.py`). Found by the live retest: the lock notice raised a 500 when Mailpit was down. `EMAIL_TIMEOUT` is 10 seconds.
- Postman run (newman, live dev server): 14 requests, 25 assertions, 0 failed. `Verify email` is skipped unless `verifyToken` is set from the Mailpit email.
- Known limits: a taken username still reveals itself on register (username uniqueness). Lock counts are approximate under heavy concurrency.
- Migration 0002 adds a unique `email`. If a dev database has users with blank emails, reset it.

## Review checklist

- [x] Password hashing uses Django's default hasher, or Argon2 if chosen.
- [x] Lock and wrong-password responses are identical.
- [x] Tokens and passwords never appear in logs.
- [x] `role` and `email_verified` cannot be set through any API.
- [x] Verification tokens are not stored in the database.

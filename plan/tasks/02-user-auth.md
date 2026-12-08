# 02. User Auth

**Goal:** registration, JWT authentication (login and refresh), and the permission-code model with default deny.

**Depends on:** 01
**Branch:** `feature/accounts`

## Subtasks

- [x] 2.1 Create the `accounts` app with the custom `User` (migrations `0001` and `0002`) and set `AUTH_USER_MODEL`. Fields: `role` (`ADMIN`, `CUSTOMER`). Make email unique.
- [x] 2.2 `RegisterSerializer`: username, email, password (minimum 12 characters, Django validators). Ignore `role`. Reject a duplicate email (case-insensitive).
- [x] 2.3 Register view: creates a `CUSTOMER` and returns 201 with `{id, username, email}`. The customer can log in and use customer endpoints at once.
- [x] 2.4 Login view using a `LoginSerializer` on top of `TokenObtainPairSerializer`: one generic error for an unknown username, a wrong password, or an inactive account.
- [x] 2.5 `POST /auth/token/refresh/` returns a new access token.
- [x] 2.6 `accounts/permissions.py`: `Code` enum, `ROLE_BUNDLES`, `has_codes()`, `HasCodes` permission class with default deny.
- [x] 2.7 `GET` and `PATCH /auth/me/`. `role` and `email` are read-only.
- [x] 2.8 Postman: `Health`, `Auth`, and `Auth error cases` folders. Login tests store the tokens.

## Acceptance

- Register, login, refresh, and read `/auth/me/` work end to end.
- A wrong password and an unknown username get the same response.
- The customer bundle holds no admin code.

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
| T2-18 | api | Expired access token on `/auth/me/` | 401 |
| T2-19 | api | Newly registered customer on a stub endpoint that needs `orders.place` | 200 |
| T2-20 | api | `PATCH /auth/me/` with `role` and `email` | Fields unchanged |
| T2-21 | unit | Parametrised over every code: customer bundle | Admin-only codes absent |

## Review checklist

- [ ] Password hashing uses Django's default hasher, or Argon2 if chosen.
- [ ] Lock and wrong-password responses are identical.
- [ ] Tokens and passwords never appear in logs.
- [ ] `role` cannot be set through any API.

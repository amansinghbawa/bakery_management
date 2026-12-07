# 07. Hardening and Scalability

**Goal:** cross-cutting checks that cover every task: the permission matrix, pagination, logging hygiene, and coverage.

**Depends on:** 02, 05, 06
**Branch:** `test/suite-hardening` (pagination and health landed in tasks 01 to 06, so no other branches were needed)

## Subtasks

- [x] 7.2 Permission matrix test: generated from the table in `plan.md` section 5. Covers anonymous, customer, and admin.
- [x] 7.3 Pagination check: every list endpoint returns `count`, `next`, `previous`, and `results`.
- [x] 7.5 Logging hygiene: request logs never contain `Authorization` values, passwords, or tokens. Add a log filter that redacts them.
- [x] 7.7 Coverage report. Target at least 85% on services and pure modules.

## Acceptance

- The permission matrix passes for every role.
- Adding a list endpoint without pagination fails the build.
- Tests, `ruff check`, and `makemigrations --check` pass on a clean clone.

## Test cases

| ID | Layer | Case | Expected |
|---|---|---|---|
| T7-02 | api | Permission matrix (11 endpoints by 3 roles: anonymous, customer, admin) | Status matches the table |
| T7-03 | api | Every list endpoint (six) | Pagination keys present |
| T7-04 | unit | Log capture during register, login, and order requests | No password, token, or `Authorization` value in output |
| T7-08 | unit | Coverage on `catalog/costing.py`, `discounts/engine.py`, and `orders/services.py` | At least 85% |
| T7-09 | unit | `ruff check .` | Zero errors |
| T7-10 | unit | `python manage.py makemigrations --check` | No pending changes |

## Notes

- Tests: `common/tests/test_hardening.py` (T7-02 to T7-04, `seed_demo`).
- 7.2 The matrix is one table in the test, taken from `plan.md` section 5: 11 endpoints for anonymous, customer, and admin. Following that table, ADMIN does not hold `products.view_active`, `orders.place`, or `orders.view_own` (admins use the admin endpoints). `plan.md` and `design.md` are updated.
- 7.3 List endpoints are discovered from the URL conf (6 of them); the test fails if one is added without updating the count.
- 7.5 `common/logging.py: RedactSecretsFilter` is on the console handler. It redacts bearer tokens, JWTs, and password/token/refresh/access values. The flow test checks the app logs no secrets in the first place. Gunicorn's access log drops the query string (task 08 entrypoint), so query values do not reach access logs.
- The seven PostgreSQL-only concurrency tests (T3-25, T3-26, T4-06, T5-23, T5-39, T6-17, T6-18) run with the Docker test command: `docker compose run --rm web python manage.py test --settings=config.settings.test`.
- 7.7 Coverage: 97% overall; `costing.py`, the validators, and `seed_demo` at 100%; `engine.py` 95%; `orders/services.py` 94% (the uncovered lines are the race handler, reached by the PostgreSQL test).

## Review checklist

- [ ] The permission matrix is generated from one source, not copied by hand.
- [ ] Tests that need PostgreSQL are marked and documented.

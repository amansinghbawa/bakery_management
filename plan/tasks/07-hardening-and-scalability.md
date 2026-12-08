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

## Review checklist

- [ ] The permission matrix is generated from one source, not copied by hand.
- [ ] Tests that need PostgreSQL are marked and documented.

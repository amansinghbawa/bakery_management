# 07. Hardening and Scalability

**Goal:** cross-cutting checks that cover every task: the permission matrix, route declarations, pagination, query budgets, shared throttles, logging hygiene, and coverage.

**Depends on:** 02, 05, 06
**Branch:** `test/suite-hardening` (pagination and health landed in tasks 01 to 06, so no other branches were needed)

## Subtasks

- [x] 7.1 Route declaration test: every URL pattern declares `required_codes` for every action it exposes. Fails the build otherwise.
- [x] 7.2 Permission matrix test: generated from the table in `plan.md` section 5. Covers anonymous, customer, and admin.
- [x] 7.3 Pagination check: every list endpoint returns `count`, `next`, `previous`, and `results`.
- [x] 7.4 Query budget tests (`assertNumQueries`) for the bill, order history, admin item detail, and inventory summary.
- [x] 7.5 Logging hygiene: request logs never contain `Authorization` values, passwords, or tokens. Add a log filter that redacts them.
- [ ] 7.6 Throttles across two app processes using Redis (Compose-only test).
- [x] 7.7 Coverage report. Target at least 85% on services and pure modules.

## Acceptance

- Adding a new route without `required_codes` fails the build.
- The permission matrix passes for every role.
- Tests, `ruff check`, and `makemigrations --check` pass on a clean clone.

## Test cases

| ID | Layer | Case | Expected |
|---|---|---|---|
| T7-01 | unit | Route declaration check, with one temporary undeclared view | Test fails; passes after removing the view |
| T7-02 | api | Permission matrix (13 endpoints by 3 roles: anonymous, customer, admin) | Status matches the table |
| T7-03 | api | Every list endpoint | Pagination keys present |
| T7-04 | unit | Log capture during register, login, and order requests | No password, token, or `Authorization` value in output |
| T7-06 | manual | Two `web` containers share the `ip` counter | 301 requests split across both are throttled |
| T7-08 | unit | Coverage on `catalog/costing.py`, `discounts/engine.py`, and `orders/services.py` | At least 85% |
| T7-09 | unit | `ruff check .` | Zero errors |
| T7-10 | unit | `python manage.py makemigrations --check` | No pending changes |
| T7-11 | api | Query budget on bill endpoint with 1 and 10 lines | Same count |

## Review checklist

- [ ] The permission matrix is generated from one source, not copied by hand.
- [ ] Tests that need Redis or PostgreSQL are marked and documented.

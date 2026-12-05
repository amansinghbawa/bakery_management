# 07. Hardening and Scalability

**Goal:** cross-cutting checks that cover every task: the permission matrix, route declarations, pagination, query budgets, shared throttles, cleanup jobs, logging hygiene, security scans, and CI.

**Depends on:** 02, 05, 06
**Branches:** `feature/pagination-and-healthz`, `test/suite-hardening`, `chore/security-scan`

## Subtasks

- [ ] 7.1 Route declaration test: every URL pattern declares `required_codes` for every action it exposes. Fails the build otherwise.
- [ ] 7.2 Permission matrix test: generated from the table in `plan.md` section 5. Covers anonymous, customer, unverified customer, admin, and `SERVICE`.
- [ ] 7.3 Pagination check: every list endpoint returns `count`, `next`, `previous`, and `results`.
- [ ] 7.4 Query budget tests (`assertNumQueries`) for the bill, order history, admin item detail, and inventory summary.
- [ ] 7.5 Logging hygiene: request logs never contain `Authorization` values, passwords, or tokens. Add a log filter that redacts them.
- [ ] 7.6 Cleanup commands: `flushexpiredtokens` scheduled, and `expire_idempotency_keys` idempotent.
- [ ] 7.7 Throttles across two app processes using Redis (Compose-only test).
- [ ] 7.8 `bandit` and `pip-audit` run clean, or accepted findings are documented.
- [ ] 7.9 GitHub Actions workflow: tests, `ruff`, `bandit`, `pip-audit`, and `makemigrations --check`.
- [ ] 7.10 Coverage report. Target at least 85% on services and pure modules.

## Acceptance

- Adding a new route without `required_codes` fails the build.
- The permission matrix passes for every role.
- CI passes on a clean clone.

## Test cases

| ID | Layer | Case | Expected |
|---|---|---|---|
| T7-01 | unit | Route declaration check, with one temporary undeclared view | Test fails; passes after removing the view |
| T7-02 | api | Permission matrix (every endpoint by role) | Status matches the table |
| T7-03 | api | Every list endpoint | Pagination keys present |
| T7-04 | unit | Log capture during login, verify, and order requests | No password, token, or `Authorization` value in output |
| T7-05 | service | Run `expire_idempotency_keys` twice | No error; second run clears zero |
| T7-06 | manual | Two `web` containers share the `ip` counter | 301 requests split across both are throttled |
| T7-07 | manual | `bandit -r .` and `pip-audit` | No high-severity findings; no unaccepted known vulnerabilities |
| T7-08 | unit | Coverage on `catalog/costing.py`, `discounts/engine.py`, and `orders/services.py` | At least 85% |
| T7-09 | unit | `ruff check .` | Zero errors |
| T7-10 | unit | `python manage.py makemigrations --check` | No pending changes |
| T7-11 | api | Query budget on bill endpoint with 1 and 10 lines | Same count |

## Review checklist

- [ ] The permission matrix is generated from one source, not copied by hand.
- [ ] Tests that need Redis or PostgreSQL are marked and documented.
- [ ] CI uses the same commands as the README.

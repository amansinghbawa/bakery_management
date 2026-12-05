# 07. Hardening and Scalability

**Goal:** cross-cutting checks that cover every task: the permission matrix, route declarations, pagination, query budgets, shared throttles, cleanup jobs, logging hygiene, security scans, and CI.

**Depends on:** 02, 05, 06
**Branch:** `test/suite-hardening` (pagination and health landed in tasks 01 to 06; the scan setup is here, so the other two branches were not needed)

## Subtasks

- [x] 7.1 Route declaration test: every URL pattern declares `required_codes` for every action it exposes. Fails the build otherwise.
- [x] 7.2 Permission matrix test: generated from the table in `plan.md` section 5. Covers anonymous, customer, unverified customer, admin, and `SERVICE`.
- [x] 7.3 Pagination check: every list endpoint returns `count`, `next`, `previous`, and `results`.
- [x] 7.4 Query budget tests (`assertNumQueries`) for the bill, order history, admin item detail, and inventory summary.
- [x] 7.5 Logging hygiene: request logs never contain `Authorization` values, passwords, or tokens. Add a log filter that redacts them.
- [x] 7.6 Cleanup commands: `flushexpiredtokens` scheduled, and `expire_idempotency_keys` idempotent.
- [ ] 7.7 Throttles across two app processes using Redis (Compose-only test).
- [x] 7.8 `bandit` and `pip-audit` run clean, or accepted findings are documented.
- [x] 7.9 GitHub Actions workflow: tests, `ruff`, `bandit`, `pip-audit`, and `makemigrations --check`.
- [x] 7.10 Coverage report. Target at least 85% on services and pure modules.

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

## Notes

- Tests: `common/tests/test_hardening.py` (T7-01 to T7-05, T7-11, client IP, `seed_demo`).
- 7.1 `common/routes.py: undeclared_routes()` walks the URL conf. Every DRF action must have `required_codes`, unless the view is listed in `PUBLIC_VIEWS` with a reason. A temporary undeclared view proves the check fails (T7-01).
- 7.2 The matrix is one table in the test, taken from `plan.md` section 5 and extended with the unverified and `SERVICE` roles. Following that table, ADMIN no longer holds `products.view_active`, `orders.place`, or `orders.view_own` (admins use the admin endpoints). `plan.md` and `design.md` are updated.
- 7.3 List endpoints are discovered from the URL conf (7 of them); the test fails if one is added without updating the count. The inventory summary is one document, not a list.
- 7.4 Query budgets: bill (T7-11, here), order history (T5-29), admin item detail (T3-18), inventory summary (T4-12).
- 7.5 `common/logging.py: RedactSecretsFilter` is on the console handler. It redacts bearer tokens, JWTs, and password/token/refresh/access values. The flow test checks the app logs no secrets in the first place. Gunicorn's access log drops the query string (task 08 entrypoint), so verification tokens do not reach access logs.
- 7.6 `flushexpiredtokens` and `expire_idempotency_keys` run from the cron service (task 08). Running the key cleanup twice clears zero the second time (T7-05).
- 7.7 (two `web` containers sharing the Redis `ip` counter) is a manual Compose check and is still open: it needs Docker.
- 7.8 bandit: 0 findings on application code. Test files are excluded in `pyproject.toml` (fixed test passwords, B105/B106). pip-audit: runtime packages have no known vulnerabilities. The full dev list flags `filelock` 4.1.0 (dev tooling only, pulled in by pip-audit itself); the fixed 4.2.1 is not on the package index this sandbox uses. On the public index the unpinned dependency resolves to the fixed release. Accepted for now; recheck in CI.
- 7.9 `.github/workflows/ci.yml` runs lint, the migration check, tests with coverage (fails under 85%), bandit, and pip-audit, on PostgreSQL. The two PostgreSQL-only concurrency tests run there.
- 7.10 Coverage: 96% overall; `costing.py`, the validators, and `seed_demo` at 100%; `engine.py` 97%; `orders/services.py` 94% (the uncovered lines are the race handler, reached by the PostgreSQL test).

## Review checklist

- [ ] The permission matrix is generated from one source, not copied by hand.
- [ ] Tests that need Redis or PostgreSQL are marked and documented.
- [ ] CI uses the same commands as the README.

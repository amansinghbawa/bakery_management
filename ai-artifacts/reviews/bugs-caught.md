# Bugs Caught

Bugs found while building, most of them in AI-written code. Each was caught by a test, a check, or a live run, and each code fix has a test.

**Origin** says where the fault came from: *AI code* (Claude wrote it), *AI config* (Dockerfile, settings, `.env.example`), *AI test setup*, or *Dependency*.

| # | Task | Origin | Bug | Caught by | Fix and test |
|---|---|---|---|---|---|
| 2 | 06 | AI code | A customer typing the correct password at `/admin/login/` was refused as non-staff and counted as a failure. Five tries locked their API account. | Live admin lockout run | Only a wrong password counts. T6-14 |
| 3 | 03 | AI code | Costing wrapped inputs in `Decimal(...)`, which silently accepted floats. | Unit test `test_float_is_rejected` | Decimal-only arithmetic, so a float raises `TypeError` |
| 4 | 03 | AI code | Full `PUT` on an item returned 403 instead of 405: the default-deny rule blocked the undeclared `update` action. | API test | `update` declared; the view answers 405 |
| 5 | 04 | AI code | A service-level `ValidationError` (zero stock delta) became a 500 through the API. | API test `test_zero_delta_through_api_is_400` | The exception handler maps Django `ValidationError` to 400 |
| 6 | 05 | AI code | Order history came back oldest first. Django ignores `Meta.ordering` on `GROUP BY` queries (the item count annotation). | T5-28 | Explicit `order_by("-created_at", "-id")` |
| 7 | 05 | AI test setup | Tests failed with 429: throttle counters leaked between tests through the shared cache. | API tests | `cache.clear()` in `setUp` |
| 8 | 06 | AI code | The admin "Restock" action changed nothing: it rebuilt the whole action form, whose choices are empty outside the admin. | T6-07 | Validate only the quantity field; the action is all-or-nothing |
| 9 | 07 | AI code | ADMIN held customer codes, so admins got 200 on `/products/` and `/orders/`, against the plan's endpoint table. | Permission matrix written from the plan table | ADMIN bundle excludes the customer-facing codes. T7-02 |
| 10 | 07 | AI config | Gunicorn's access log printed full URLs, so any value in the query string would be logged. | Log hygiene review (task 07.5) | Access log uses the path without the query string |
| 11 | 08 | AI config | Inline `# comments` in `.env` were read by django-environ as part of the value (for example `config.settings.dev  # production: ...`). | Parsing check before committing `.env.example` | Comments on their own lines; README warns |
| 13 | 07 | AI config | The development server's request log (`runserver`) printed `?token=` values: Django gives `django.server` its own handler, which skipped the redaction filter. | Live run (dev server logs) | `django.server` routed through the redacting console handler; test `test_dev_server_request_log_is_redacted` |
| 14 | 08 | AI config | The `web` container exited at start with `Permission denied` on `/app/manage.py`. `COPY` keeps host file modes, and the checkout had owner-only modes (600), so the non-root `app` user could not read the code. | First real `docker compose up` on the Mac (container logs) | The build runs `chmod -R a+rX /app`; the image no longer depends on local file modes |

## Summary

| Caught by | Bugs |
|---|---|
| Unit or API test written from the task's test table | 3, 4, 5, 6, 7, 8 |
| Test written from the plan instead of the code | 9 |
| Live run (dev server, real Docker) | 2, 13, 14 |
| Review (log hygiene, parsing check) | 10, 11 |

Four of the fourteen passed every unit test and were found only by running the system. That is why every task ends with a live run (decision D16 in [`../decision-log.md`](../decision-log.md)).

## Process mistakes (not code bugs)

- A commit meant to be split four ways swept in every staged file. It was undone and redone with explicit paths and a staged-diff check before each commit.
- A verification script killed a gunicorn worker instead of the master, so the dev server kept the port and answered "production" checks. The missing HSTS header exposed it; the script now stops gunicorn by its master PID.
- A restack after rewriting a parent branch picked the wrong fork point. It was aborted and redone by hand, and the script now tracks parents rewritten in the same run.

# Issues Caught by Verification

AI-written code was treated as a draft. Every task had to pass the developer's checks before it was ticked: the task's test table, a test written from the plan, a log and security review, and a live run. This file lists what those checks caught in the AI's output. Each item was fixed before submission, and each code fix has a test.

**Origin** says what the AI produced: *AI code*, *AI config* (Dockerfile, settings, `.env.example`), or *AI test setup*.

| # | Task | Origin | Bug | Caught by | Fix and test |
|---|---|---|---|---|---|
| 1 | 02 | AI code | The fifth failed login sends a lock notice. With the mail server down, the exception became a 500, and registration would have failed the same way. | Developer-requested live run of the admin login, mail server down | Email sends log and return; `EMAIL_TIMEOUT` 10 s. T2-27, T2-28 |
| 2 | 06 | AI code | A customer typing the correct password at `/admin/login/` was refused as non-staff and counted as a failure. Five tries locked their API account. | Developer-requested live admin lockout run | Only a wrong password counts. T6-14 |
| 3 | 03 | AI code | Costing wrapped inputs in `Decimal(...)`, which silently accepted floats. | Unit test `test_float_is_rejected` | Decimal-only arithmetic, so a float raises `TypeError` |
| 4 | 03 | AI code | Full `PUT` on an item returned 403 instead of 405: the default-deny rule blocked the undeclared `update` action. | API test | `update` declared; the view answers 405 |
| 5 | 04 | AI code | A service-level `ValidationError` (zero stock delta) became a 500 through the API. | API test `test_zero_delta_through_api_is_400` | The exception handler maps Django `ValidationError` to 400 |
| 6 | 05 | AI code | Order history came back oldest first. Django ignores `Meta.ordering` on `GROUP BY` queries (the item count annotation). | T5-28 | Explicit `order_by("-created_at", "-id")` |
| 7 | 05 | AI test setup | Tests failed with 429: throttle counters leaked between tests through the shared cache. | API tests | `cache.clear()` in `setUp` |
| 8 | 06 | AI code | The admin "Restock" action changed nothing: it rebuilt the whole action form, whose choices are empty outside the admin. | T6-07 | Validate only the quantity field; the action is all-or-nothing |
| 9 | 07 | AI code | ADMIN held customer codes, so admins got 200 on `/products/` and `/orders/`, against the plan's endpoint table. | Permission matrix written from the plan's endpoint table | ADMIN bundle excludes the customer-facing codes. T7-02 |
| 10 | 07 | AI config | Gunicorn's access log printed full URLs, so verification tokens in `?token=` would be logged. | Log hygiene review (task 07.5) | Access log uses the path without the query string |
| 11 | 08 | AI config | Inline `# comments` in `.env` were read by django-environ as part of the value (for example `config.settings.dev  # production: ...`). | Parsing check before committing `.env.example` | Comments on their own lines; README warns |
| 12 | 07 | AI config | The development server's request log (`runserver`) printed `?token=` values: Django gives `django.server` its own handler, which skipped the redaction filter. | Developer's Mailpit email check | `django.server` routed through the redacting console handler; test `test_dev_server_request_log_is_redacted` |
| 13 | 08 | AI config | The `web` container exited at start with `Permission denied` on `/app/manage.py`. `COPY` keeps host file modes, and the checkout had owner-only modes (600), so the non-root `app` user could not read the code. | The developer's own `docker compose up` (container logs) | The build runs `chmod -R a+rX /app`; the image no longer depends on local file modes |

## Summary

| Developer's check | Items |
|---|---|
| Unit or API test from the task's test table | 3, 4, 5, 6, 7, 8 |
| Test written from the plan, not the code | 9 |
| Live run (dev server, Mailpit, Docker) | 1, 2, 12, 13 |
| Log and configuration review | 10, 11 |

All thirteen were fixed before submission. Four of them pass any unit test and show up only when the system runs, which is why the developer made a live run part of every task (decision D16 in [`../decision-log.md`](../decision-log.md)).

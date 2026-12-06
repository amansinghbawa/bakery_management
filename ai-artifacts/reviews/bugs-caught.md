# Issues Caught by Verification

AI-written code was treated as a draft. Every task had to pass the developer's checks before it was ticked: the task's test table, a test written from the plan, a log and security review, and a live run. This file lists what those checks caught in the AI's output. Each item was fixed before submission, and each code fix has a test.

**Origin** says what the AI produced: *AI code*, *AI config* (Dockerfile, settings, `.env.example`), *AI docs*, or *AI test setup*.

| # | Task | Origin | Bug | Caught by | Fix and test |
|---|---|---|---|---|---|
| 1 | 03 | AI code | Costing wrapped inputs in `Decimal(...)`, which silently accepted floats. | Unit test `test_float_is_rejected` | Decimal-only arithmetic, so a float raises `TypeError` |
| 2 | 03 | AI code | Full `PUT` on an item returned 403 instead of 405: the default-deny rule blocked the undeclared `update` action. | API test | `update` declared; the view answers 405 |
| 3 | 04 | AI code | A service-level `ValidationError` (zero stock delta) became a 500 through the API. | API test `test_zero_delta_through_api_is_400` | The exception handler maps Django `ValidationError` to 400 |
| 4 | 05 | AI code | Order history came back oldest first. Django ignores `Meta.ordering` on `GROUP BY` queries (the item count annotation). | T5-28 | Explicit `order_by("-created_at", "-id")` |
| 5 | 06 | AI code | The admin "Restock" action changed nothing: it rebuilt the whole action form, whose choices are empty outside the admin. | T6-07 | Validate only the quantity field; the action is all-or-nothing |
| 6 | 07 | AI code | ADMIN held customer codes, so admins got 200 on `/products/` and `/orders/`, against the plan's endpoint table. | Permission matrix written from the plan's endpoint table | ADMIN bundle excludes the customer-facing codes. T7-02 |
| 7 | 07 | AI config | Gunicorn's access log printed full URLs, so any value in the query string would be logged. | Log hygiene review (task 07.5) | Access log uses the path without the query string |
| 8 | 08 | AI config | Inline `# comments` in `.env` were read by django-environ as part of the value (for example `config.settings.dev  # production: ...`). | Parsing check before committing `.env.example` | Comments on their own lines; README warns |
| 9 | 07 | AI config | The development server's request log (`runserver`) printed `?token=` values: Django gives `django.server` its own handler, which skipped the redaction filter. | Developer's live run (dev server logs) | `django.server` routed through the redacting console handler; test `test_dev_server_request_log_is_redacted` |
| 10 | 08 | AI config | The `web` container exited at start with `Permission denied` on `/app/manage.py`. `COPY` keeps host file modes, and the checkout had owner-only modes (600), so the non-root `app` user could not read the code. | The developer's own `docker compose up` (container logs) | The build runs `chmod -R a+rX /app`; the image does not depend on local file modes |
| 11 | 03, 06 | AI code | A deactivated ingredient could still be used in a new or replaced recipe: the recipe serializer accepted any ingredient, and the admin inline had the same gap. | Dev testing: the developer's module-by-module code walkthrough | `validate_active_ingredients`, shared by the API and the admin inline. T3-21, T6-13 |
| 12 | 04 | AI code | The stock endpoint returned `stock_quantity`, and the `insufficient_stock` details returned `available` and `requested`, as strings, while the product list and the order 409 use integers. | Dev testing: response types compared across endpoints | Integers everywhere; the API test and the Postman assertion check the type |
| 13 | 05 | AI code | `orders/management/commands/` was an empty package with no command. | Dev testing: code walkthrough | Package removed |
| 14 | 09 | AI docs | The demo script started Docker with `docker compose --profile dev`, but the Compose file defines no profiles. | Dev testing: every command in the docs run as written | The demo script uses the README's commands |

## Summary

| Developer's check | Items |
|---|---|
| Unit or API test from the task's test table | 1, 2, 3, 4, 5 |
| Test written from the plan, not the code | 6 |
| Live run (dev server, Docker) | 9, 10 |
| Log and configuration review | 7, 8 |
| Dev testing: code walkthrough and running the documented commands | 11, 12, 13, 14 |

All fourteen were fixed before submission, each in the branch where it started. Two of them pass any unit test and show up only when the system runs, which is why the developer made a live run part of every task (decision D12 in [`../decision-log.md`](../decision-log.md)).

# 10. Bill PDF by Email (Celery)

**Goal:** when a customer places an order, the bill is generated as a PDF in the background and emailed to them. Placing the order never waits for the PDF or the mail server.

**Depends on:** 05 (orders and bills), 08 (Docker)
**Branch:** `feature/bill-pdf-email`

## Design

| Concern | Choice | Why |
|---|---|---|
| Background work | Celery worker | The order request returns as soon as the order commits; slow PDF rendering or a slow mail server does not hold the request or the row locks |
| Broker | Redis | Light, standard Celery broker; one more container. No result backend: the task's result is not read |
| When the task is queued | `transaction.on_commit` inside order placement, only for a new order | A rolled-back order never sends an email; an idempotent replay does not send a second one |
| PDF | ReportLab | Pure Python, no system libraries in the image |
| PDF content | Built from `build_bill(order)`, the customer bill | Snapshots only, so the PDF matches the API bill exactly; no cost or margin fields |
| Recipient | The order's customer email | Never an address from the request |
| Retries | Automatic retry with backoff on mail errors (`SMTPException`, `OSError`), up to 5 times | Mail servers fail transiently |
| Duplicate sends | `Order.bill_emailed_at` set after a successful send; a task for an order already emailed does nothing | Retries and redelivery do not send the bill twice. Delivery is at least once: a crash between sending and saving the timestamp can still repeat one email |
| Mail in development | Console backend locally; Mailpit in Docker (`docker-compose.override.yml`, web UI on port 8025) | Mail can be checked without a real mail server. The production Compose command does not load the override, so Mailpit never runs there |
| Configuration | `CELERY_BROKER_URL`, `EMAIL_URL`, `DEFAULT_FROM_EMAIL` from the environment | Same pattern as the other settings |

## Subtasks

- [x] 10.1 Add `celery[redis]` and `reportlab`; `config/celery.py` with the app loaded from Django settings (`CELERY_` prefix).
- [x] 10.2 Settings: broker URL, task time limits, late acknowledgement, email from `EMAIL_URL`; tests run tasks eagerly with the in-memory mail backend.
- [x] 10.3 `orders/pdf.py: render_bill_pdf(bill) -> bytes` from the bill dictionary.
- [x] 10.4 `Order.bill_emailed_at` (migration); read-only in the Django Admin.
- [x] 10.5 `orders/tasks.py: send_bill_email(order_id)`: skip if already emailed or the order is missing, render, send with the PDF attached, set `bill_emailed_at`; retry on mail errors.
- [x] 10.6 Queue the task with `transaction.on_commit` when a new order is created.
- [x] 10.7 Compose: `redis` and `worker` services; `docker-compose.override.yml` with Mailpit for development; `.env.example` entries.
- [x] 10.8 README: how the bill email works and how to see it in Mailpit.

## Test cases

| ID | Layer | Case | Expected |
|---|---|---|---|
| T10-01 | unit | Render a bill with two lines and a discount | Valid PDF bytes containing the order number, item names, discount, and grand total |
| T10-02 | unit | Rendered PDF for a customer bill | No cost or margin values in the PDF |
| T10-03 | service | Place a new order | Exactly one email task queued, after commit, for that order |
| T10-04 | service | Replay with the same `Idempotency-Key` | No second task queued |
| T10-05 | service | Order rejected for insufficient stock | No task queued |
| T10-06 | service | Run the task | One email to the customer, subject with the order number, a `bill-<id>.pdf` attachment; `bill_emailed_at` set |
| T10-07 | service | Run the task again for the same order | No second email |
| T10-08 | service | Run the task for an order id that does not exist | No email, no exception |
| T10-09 | service | Mail server error during send | Task retries; `bill_emailed_at` stays empty |
| T10-10 | manual | Docker: place an order through the API | Email with the PDF in Mailpit within seconds; order response not delayed |

## Acceptance

- Placing an order returns as before; the email arrives without the request waiting for it.
- The PDF shows the same lines and totals as `GET /orders/{id}/bill/`.
- The full suite, `ruff`, and the migration check pass.

## Notes

- Tests T10-01 to T10-09 are in `orders/tests/test_bill_email.py`. The suite has 140 tests (2 PostgreSQL-only, skipped on SQLite).
- T10-10 (Docker): orders placed through the API returned in 0.05 to 0.15 s after warm-up; each new order produced one email with `bill-<id>.pdf` in Mailpit; the idempotent replay sent nothing; `bill_emailed_at` was set on every order. The full suite passed in the container on PostgreSQL, and the Postman collection passed (41 requests, 74 assertions).
- Found in Docker testing: ReportLab 5.1.3 needs Pillow 13, which needs Python 3.11 or later; the image runs Python 3.10. Pinned ReportLab 5.1.0 (Pillow 12.3).
- Found in Docker testing: the worker used the default broker URL (`localhost`) when `.env` had no `CELERY_BROKER_URL`. `docker-compose.yml` now sets it to the `redis` service, next to `DATABASE_URL`.
- Found in review of the PDF: the placed time showed the UTC offset twice. It now shows the business timezone name.
- Redis runs without persistence or a password, reachable only inside the Compose network. A production deployment with an external Redis should use a password (`redis://:password@host:6379/0`).

## Review checklist

- [x] No cost or margin data in the PDF or the email.
- [x] The task is queued only after commit, and only for new orders.
- [x] A retried task cannot send the same bill twice after a successful send.
- [x] Mailpit runs only in development.

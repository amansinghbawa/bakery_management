# 10. Bill PDF by Email (Celery)

**Goal:** when a customer places an order, the bill is generated as a PDF in the background and emailed to them. Placing the order never waits for the PDF or the mail server. Customers can also download their own bill PDF and ask for the email again.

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
| PDF download and resend access | `orders.view_own`, and the customer's own queryset | The same two layers as the bill: the code keeps admins and anonymous users out (403, 401); the queryset makes another customer's order a 404, so its existence is not revealed |
| Errors on the PDF endpoint | A PDF renderer that returns errors as the standard JSON body | A client asking for `application/pdf` still gets a readable 404 or 403, not a broken PDF |
| Resend abuse | A cooldown (`BILL_EMAIL_RESEND_COOLDOWN_SECONDS`, 60 by default) after the last send: 429 `resend_too_soon` with `retry_after_seconds` | The endpoint cannot be used to flood a customer's inbox |
| Resend duplicates | The resend passes its request time; the task skips if the bill was emailed after it | An automatic email still in the queue and a resend do not both send |
| Broker outage | Queueing at order time uses `on_commit(..., robust=True)`: the error is logged and the order still succeeds. The resend endpoint answers 503 `email_unavailable` | A Redis outage never fails a committed order; the customer can resend later |

## Subtasks

- [x] 10.1 Add `celery[redis]` and `reportlab`; `config/celery.py` with the app loaded from Django settings (`CELERY_` prefix).
- [x] 10.2 Settings: broker URL, task time limits, late acknowledgement, email from `EMAIL_URL`; tests run tasks eagerly with the in-memory mail backend.
- [x] 10.3 `orders/pdf.py: render_bill_pdf(bill) -> bytes` from the bill dictionary.
- [x] 10.4 `Order.bill_emailed_at` (migration); read-only in the Django Admin.
- [x] 10.5 `orders/tasks.py: send_bill_email(order_id)`: skip if already emailed or the order is missing, render, send with the PDF attached, set `bill_emailed_at`; retry on mail errors.
- [x] 10.6 Queue the task with `transaction.on_commit` when a new order is created.
- [x] 10.7 Compose: `redis` and `worker` services; `docker-compose.override.yml` with Mailpit for development; `.env.example` entries.
- [x] 10.8 README: how the bill email works and how to see it in Mailpit.
- [x] 10.9 `GET /orders/{id}/bill/pdf/` (`orders.view_own`, own orders only): the bill as a PDF download.
- [x] 10.10 `POST /orders/{id}/bill/email/` (`orders.view_own`, own orders only): queue the email again, with a cooldown; 503 if the broker is down.
- [x] 10.11 Permission matrix rows, `plan.md` endpoint list, and Postman requests for both endpoints.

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
| T10-11 | api | Customer downloads their own bill PDF | 200, `application/pdf`, `attachment; filename="bill-<id>.pdf"`, PDF with the order number |
| T10-12 | api | Another customer requests the PDF (JSON, PDF, or any `Accept`) | 404 in the JSON error shape; no PDF bytes |
| T10-13 | api | Admin or anonymous requests a customer's PDF | 403 or 401 |
| T10-14 | api | Customer resends their own bill; another customer, admin, or anonymous tries | 202 and one task queued with `requested_at`; 404, 403, 401, nothing queued |
| T10-15 | api | Resend within the cooldown; resend after it | 429 `resend_too_soon` with `retry_after_seconds`; 202 |
| T10-16 | api | Resend while the broker is down | 503 `email_unavailable` |
| T10-17 | service | Resend task requested after the last send; resend covered by a later send | Second email sent; no second email |
| T10-18 | service | Broker down when a new order commits | Order created and returned; error logged |

## Acceptance

- Placing an order returns as before; the email arrives without the request waiting for it.
- The PDF shows the same lines and totals as `GET /orders/{id}/bill/`.
- The full suite, `ruff`, and the migration check pass.

## Notes

- Tests T10-01 to T10-09 and T10-11 to T10-18 are in `orders/tests/test_bill_email.py`; the permission matrix (`common/tests/test_hardening.py`) has rows for both new endpoints. The suite has 151 tests (2 PostgreSQL-only, skipped on SQLite).
- T10-10 (Docker): orders placed through the API returned in 0.05 to 0.15 s after warm-up; each new order produced one email with `bill-<id>.pdf` in Mailpit; the idempotent replay sent nothing; `bill_emailed_at` was set on every order. The full suite passed in the container on PostgreSQL, and the Postman collection passed (44 requests, 80 assertions).
- Docker, download and resend: own PDF 200 with the attachment header; another customer 404 in JSON (also with `Accept: application/pdf`); admin 403; anonymous 401; resend right after the automatic email 429; resend after the cooldown 202 and a second email in Mailpit. With Redis stopped: a new order still returned 201 and the error was logged; resend returned 503; after Redis restarted, resend returned 202 and the bill arrived.
- Found in design review: queueing the email after commit could raise if the broker was down and turn a committed order into a 500. The task is now queued with `robust=True` (T10-18).
- Found in Docker testing: ReportLab 5.1.3 needs Pillow 13, which needs Python 3.11 or later; the image runs Python 3.10. Pinned ReportLab 5.1.0 (Pillow 12.3).
- Found in Docker testing: the worker used the default broker URL (`localhost`) when `.env` had no `CELERY_BROKER_URL`. `docker-compose.yml` now sets it to the `redis` service, next to `DATABASE_URL`.
- Found in review of the PDF: the placed time showed the UTC offset twice. It now shows the business timezone name.
- Redis runs without persistence or a password, reachable only inside the Compose network. A production deployment with an external Redis should use a password (`redis://:password@host:6379/0`).

## Review checklist

- [x] No cost or margin data in the PDF or the email.
- [x] The task is queued only after commit, and only for new orders.
- [x] A retried task cannot send the same bill twice after a successful send.
- [x] Mailpit runs only in development.
- [x] Customers can download or resend only their own bill (404 for anyone else's); admins and anonymous users are refused.
- [x] The resend endpoint cannot flood an inbox (cooldown).

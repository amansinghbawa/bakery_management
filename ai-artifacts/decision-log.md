# Decision Log

Every decision that shaped the build, in the order it was made. Each entry says who raised it, what the options were, what was chosen and why, and where the result can be checked.

**Who** column:
- **Developer**: the developer asked for it or made the call.
- **Developer, from options**: the developer asked for options with trade-offs (Claude listed them) and chose.
- **Developer's checks**: settled by a check the developer required: the plan cross-check, the task test tables, or the live run at the end of every task (D15).

Prompt numbers (`P<n>`) refer to [`prompt-log.md`](prompt-log.md).

## Summary

| ID | Decision | Who | Prompt |
|---|---|---|---|
| D01 | Plan, design, and tasks before any code | Developer | P1, P4, P8 |
| D02 | Orders deduct finished item stock, not ingredients; assumption recorded | Developer, from options | P1 |
| D03 | Discount rules as the additional feature | Developer, from options | P1 |
| D04 | `min_order_total` is a threshold, not a discount | Developer's checks (plan cross-check) | P2 |
| D05 | Permission codes in role bundles, default deny | Developer | P3 |
| D06 | Counter plus append-only stock ledger | Developer, from options | P2 |
| D07 | Lock rows in id order, reject the whole order on any short line | Developer, from options | P2 |
| D08 | Idempotency key on order placement | Developer, from options | P2 |
| D09 | Throttle counters in Redis, shared by every container | Developer, from options | P5 |
| D10 | Hybrid login protection when Redis is down | Developer | P6 |
| D11 | Per-IP limit on every request, enforced in middleware before auth | Developer | P7 |
| D12 | Cost snapshots and a business timezone for discount dates | Developer, from options | P5 |
| D13 | Trim the plan to what the brief needs | Developer | P9 |
| D14 | One stacked branch per task | Developer | P1, P8 |
| D15 | Every task runs live (Postman with newman, curl) as well as unit tests | Developer | P13, P14 |
| D16 | Only a wrong password counts toward admin lockout | Developer's checks (live run) | P13 |
| D17 | ADMIN does not hold customer-facing codes | Developer's checks (permission matrix) | P16 |
| D18 | Redact secrets in every log, including access and dev server logs | Developer's checks (log review, live run) | P16 |
| D19 | Image must not depend on host file modes | Developer's checks (Docker run on the developer's machine) | P16 |
| D20 | Final plan in `chore/bootstrap`; each Django app created in its own task branch | Developer | P8 |

## Entries

### D01. Plan, design, and tasks before any code

- **Context.** The brief asks for a `plan.md` and a follow-up discussion where every part must be explained. Code generated straight from a brief is hard to defend line by line.
- **Options.** (a) Start coding and document after. (b) Plan, then design, then tasks with test tables, then code.
- **Chosen.** (b). `plan.md` → `plan/design.md` → `plan/tasks/01` to `plan/tasks/09` with 147 planned test cases, then code from task 01.
- **Why.** Each layer was reviewed before the next was written, so gaps were closed in prose (see [`reviews/plan-review.md`](reviews/plan-review.md)) instead of in code. The test tables also gave a done condition for each task.
- **Check.** Commits `f762f6f` to `2203fc0` contain only documents; the first code commit is `249af02`.

### D02. Orders deduct finished item stock

- **Context.** The brief says "manage inventory" and "a successful order deducts the correct quantities". It does not say from what.
- **Options.**
  | Option | For | Against |
  |---|---|---|
  | **Deduct finished items (chosen)** | Customers buy cakes, not milk; simple and testable | Ingredient stock does not move on a sale |
  | Deduct ingredients per order | Matches a "recipe drives stock" reading | Percentages alone give no absolute quantity; needs a batch definition and partial-unit rounding |
  | Both | Most complete | Two stock rules to keep consistent, more lock contention |
- **Chosen.** Finished items. The model keeps `batch_size` and `units_per_batch`, so ingredient deduction can be added in the same service.
- **Why.** It is the reading that fits the customer flow, and it keeps the stock path to one table. The ambiguity was not hidden: it is open question 1 in `plan.md` section 13.
- **Check.** [`design-notes/inventory-semantics.md`](design-notes/inventory-semantics.md); T4-05, T5-13, T5-14.

### D03. Discount rules as the additional feature

- **Options.** Discount rules, or the best-selling product report.
- **Chosen.** Discount rules. Best seller kept as a fallback and listed in the roadmap.
- **Why.** Discounts touch the order and bill path, so they show more design (priority, thresholds, dates, snapshots) and are testable as a pure function. A best-seller report is one aggregate query.
- **Check.** `discounts/engine.py`; T5-01 to T5-11.

### D04. `min_order_total` is a threshold

- **Context.** The developer's cross-check of the draft plan against the brief (P2) found that an order-level discount step had no model field to store it.
- **Chosen.** A rule with `min_order_total` applies to its lines only when the pre-discount subtotal reaches the value.
- **Why.** One rule shape, one engine path, and the subtotal is computed before any discount, so the result does not depend on rule order.
- **Check.** Correction recorded in `plan.md` section 11; [`design-notes/discounts-and-money.md`](design-notes/discounts-and-money.md).

### D05. Permission codes in role bundles

- **Context.** The developer asked for grouped permissions per role (P3), instead of a single admin check.
- **Options.**
  | Option | For | Against |
  |---|---|---|
  | `role == ADMIN` checks (`IsAdminRole`) | Smallest | Rules are spread across views; nothing names what each role may do |
  | Django groups and model permissions | Built in | Per-model CRUD does not match actions like "place order" or "view own orders"; stored in the database, so drift between environments |
  | **Codes in code, bundled per role (chosen)** | Actions named in business terms; bundles reviewed in one file; testable | A small custom permission class |
- **Chosen.** Views declare `required_codes` per action; `HasCodes` denies anything undeclared. Two roles, ADMIN and CUSTOMER.
- **Check.** [`design-notes/permissions.md`](design-notes/permissions.md); T2-21, T7-01, T7-02.

### D06. Counter plus append-only ledger

- **Options.** (a) A counter only. (b) A ledger only, summed on read. (c) Both, written in one transaction.
- **Chosen.** (c).
- **Why.** The counter is the fast read for product lists; the ledger is the audit trail and lets a test check the counter. A ledger-only design makes every product list an aggregate.
- **Check.** [`design-notes/stock-and-orders.md`](design-notes/stock-and-orders.md); T4-05 (counter equals the sum of ledger deltas), T4-04 (one target per movement), `inventory/tests/test_stock_writes.py`.

### D07. Locking and all-or-nothing orders

- **Chosen.** `select_for_update()` on the order's items, ordered by id; every line is checked before anything is written; any short line rejects the order with every failing line listed.
- **Why.** Id order prevents two orders waiting on each other in opposite order. Checking first means a 409 never leaves a half-placed order.
- **Check.** T5-14; T4-06 and T5-23 on PostgreSQL.

### D08. Idempotency key on order placement

- **Context.** A client that times out and retries could place the same order twice and deduct stock twice.
- **Chosen.** `Idempotency-Key` header. Same key and payload within 24 hours returns the original order (200); a different payload is 409. Keys are cleared after 24 hours; the order stays.
- **Check.** T5-20 to T5-23; Postman `Orders` folder shows the replay and the conflict.

### D09. Throttle counters in Redis

- **Context.** DRF's default throttle cache is per process. With several containers, "5 logins per minute" becomes 5 per container.
- **Chosen.** Redis as the cache backend for throttles, shared by every container.
- **Check.** `common/throttles.py`; T2-22 to T2-26. T7-06 is a manual Compose check.

### D10. Hybrid login protection when Redis is down

- **Context.** After D09, the developer asked whether failing closed was acceptable (P6).
- **Options.** Fail closed, fail open, or hybrid. Table in [`design-notes/hybrid-login-protection.md`](design-notes/hybrid-login-protection.md).
- **Chosen.** Hybrid: a per-process fallback limiter plus database account lockout.
- **Why.** An infrastructure fault must not lock out every user, and must not remove brute-force protection either.
- **Check.** T2-13 to T2-15, T2-26.

### D11. Per-IP limit on every request

- **Context.** The developer asked for a per-IP limit on every request (P7), authenticated or not.
- **Chosen.** Middleware that runs before authentication. A DRF throttle scope runs after authentication, so a flood of invalid tokens would be rejected with 401 without being counted.
- **Also decided.** Limits key on the socket address. `X-Forwarded-For` is set by the client, so it is not trusted.
- **Check.** `common/middleware.py`; T2-22 to T2-25.

### D12. Cost snapshots and business timezone

- **Context.** From the "what else should we consider" list (P5).
- **Chosen.** Each order line stores `unit_cost` and `line_cost`; discount dates are calendar dates in `Asia/Kolkata`.
- **Why.** Margin reports stay correct after ingredient prices change, and a promotion ends at local midnight for everyone, not at UTC midnight.
- **Check.** T5-24, T5-32, T5-35.

### D13. Trim the plan

- **Context.** After P2 and P5 the plan had grown. The developer asked to keep only what is relevant (P9).
- **Chosen.** `requirement.md` reduced to what shapes the build; caching, read replicas, PgBouncer, Celery, 2FA, and price audit history moved to the roadmap (`plan.md` section 12).
- **Why.** Each built item has to be explained in the follow-up. Roadmap items are explained as "documented, not built".

### D14. One stacked branch per task

- **Chosen.** `chore/bootstrap` → `feature/accounts` → … → `docs/readme-postman`, each built on the previous; `dev` merges them.
- **Folded.** `feature/discounts` into `feature/orders`, `feature/pagination-and-healthz` into tasks 01 to 06, `docs/plan` into `chore/bootstrap`.
- **Why folded.** Each was too small or too entangled to stand alone: discounts have no caller until orders exist.
- **Check.** [`design-notes/branching-and-delivery.md`](design-notes/branching-and-delivery.md).

### D15. Live verification for every task

- **Context.** The developer asked for the Django Admin to be run live in task 03 (P13), and for the Postman collection to grow with each task (P14). Unit tests check functions; a live run checks the system as a user meets it.
- **Chosen.** Every task ends with the suite, `ruff`, the migration check, and a live run: newman for the API, curl scripts for the Django Admin.
- **Check.** Working rule in `plan/tasks/README.md`; the final collection has 50 requests. These runs settled D16 in the same task.

### D16 to D19. Settled by the developer's checks

Each was found by a check the developer required and fixed before submission. Details in [`reviews/bugs-caught.md`](reviews/bugs-caught.md).

| ID | What was built | Item |
|---|---|---|
| D16 | Admin login counts only wrong passwords toward lockout | 1 |
| D17 | ADMIN bundle excludes `products.view_active`, `orders.place`, `orders.view_own`, as the plan's endpoint table says | 8 |
| D18 | Log redaction filter; gunicorn access log without query strings; `django.server` through the redacting handler | 9, 11 |
| D19 | `chmod -R a+rX /app` in the image build | 12 |

### D20. Final plan in bootstrap; each app in its own branch

- **Context.** With one branch per task (D14), each pull request is read against the branch before it.
- **Options.** (a) Create every app package in `chore/bootstrap`, so the settings list all apps from the first commit. (b) Bootstrap holds the plan and the shared foundation; each app is created in the branch of its task.
- **Chosen.** (b). `chore/bootstrap` holds the final development plan (`plan.md`, `requirement.md`, and `plan/` with the design, the concepts, and all nine task breakdowns), the project setup, the configuration, and the common code (error shape, pagination, money rounding, `TimeStampedModel`, health check). `accounts`, `catalog`, `inventory`, `discounts`, and `orders` are each created, with their `INSTALLED_APPS` entry, in the branch of the task that needs them. Common modules that serve one task arrive with it: the throttles and the per-IP middleware with accounts, the route declaration check with hardening.
- **Why.** Each pull request introduces one app from its first file, so no diff refers to code that does not exist yet. The plan is settled before code, so later branches change only their own task's status and notes.
- **Custom user model.** Django needs `AUTH_USER_MODEL` before the first migration. `accounts` arrives in task 02 with the custom `User` in place, and bootstrap has no app models, so no database is ever built on the default user.
- **Check.** `git ls-tree -r --name-only chore/bootstrap` lists no app folders; each task pull request adds its app.

# Concepts Glossary

Every concept the project uses, in plain language. Each row says where it appears (task or design section), so you can find the code and explain it.

## 1. Django and project structure

| Concept | What it means | Where |
|---|---|---|
| Project vs app | The project (`config/`) holds settings and URLs. Apps (`accounts`, `catalog`, ...) hold one feature each. | Task 01, design §2 |
| Settings split | `base` has shared settings. `dev`, `test`, and `prod` override only what differs. | Task 01, design §4 |
| Environment variables | Secrets and per-environment values come from the environment, never from code. | Task 01, design §4 |
| Models (ORM) | A Python class maps to a database table. Queries are written in Python, not raw SQL. | Design §3 |
| Migrations | Versioned, repeatable changes to the database schema. Created with `makemigrations`, applied with `migrate`. | Tasks 01, 02 |
| Custom user model | Our own `User` class, set with `AUTH_USER_MODEL`. It must exist before the first migration. | Task 01 |
| Constraints | Database-level rules: `unique`, `check` (for example stock >= 0), and `PROTECT` on deletes. | Design §3 |
| Indexes | Extra lookup structures so queries such as order history stay fast. | Design §3 |
| Soft delete (`is_active`) | Deactivate a record instead of deleting it, so past orders still point to something. | Task 03 |

## 2. Money and time

| Concept | What it means | Where |
|---|---|---|
| `Decimal` vs `float` | `float` cannot store `0.1` exactly. `Decimal` gives exact money math. We reject floats. | Task 01, design §7 |
| Rounding (half up) | `2.345` rounds to `2.35`. We round once per line, not per step. | Task 01, design §8 |
| UTC storage | All timestamps are stored in UTC, so they are unambiguous. | Design §8.1 |
| Business timezone | Discount dates follow `Asia/Kolkata`, so a promotion ends at the same local time for everyone. | Design §8.1, plan §4 (decision 10) |

## 3. API layer (Django REST Framework)

| Concept | What it means | Where |
|---|---|---|
| Serializer | Checks input and shapes output. The API's contract lives here. | Design §12 |
| View / viewset | The HTTP handler. It parses input, calls one service, and returns output. | Design §2 |
| Pagination | Lists return a page at a time: 20 by default, 100 at most. | Task 01, design §12 |
| Error shape | Every error uses `{"error": {"code", "message", "details"}}`. | Task 01, design §12 |
| 401 vs 403 vs 404 | 401 = not logged in. 403 = logged in but not allowed. 404 = not found, or not yours (hides that it exists). | Design §6, §12 |
| Health check | `/healthz/` returns 200 if the app and database respond. Load balancers and Docker use it. | Task 01, design §17 |
| Idempotency key | A client-sent key so a retried order is not placed twice. | Task 05, design §9 |

## 4. Authentication and authorization

| Concept | What it means | Where |
|---|---|---|
| Password hashing | Passwords are stored as one-way hashes. Validators reject weak ones (minimum 12 characters). | Task 02 |
| JWT | A signed token that proves who the caller is. We use a short-lived access token (15 min) and a longer refresh token (7 days). | Design §5 |
| Token rotation and blacklist | Each refresh token works once. Used or logged-out tokens are stored and refused. | Design §5, §5.3 |
| RBAC (role-based access) | Roles (`ADMIN`, `CUSTOMER`, `SERVICE`) decide what a user may do. | Design §6 |
| Permission codes | Actions are named codes (for example `inventory.adjust`). Roles hold sets of codes. Views declare which codes they need. | Design §6 |
| Default deny | If a view declares no code, access is refused. A test checks every route. | Design §6, §15 |
| Ownership check | Customers only see rows where `customer = request.user`. | Design §6 |
| Email verification | A signed link (`TimestampSigner`) confirms the email address. Unverified users cannot order. | Task 02, design §5.1 |
| Account lockout | Five failed logins within 15 minutes lock the account for 15 minutes. The counter is in the database. | Design §5.4 |
| CSRF | Protects form-based admin pages from forged requests. The token-based API does not need it. | Plan §5 |
| HSTS and secure cookies | Production tells browsers to use HTTPS only and sends cookies only over HTTPS. | Task 01, design §4 |

## 5. Rate limiting and network

| Concept | What it means | Where |
|---|---|---|
| Throttling | Limits how many requests a caller may make in a time window. Returns 429 when exceeded. | Task 02, design §5.2 |
| Scopes | Separate limits for `ip`, `login`, `register`, `orders`, `user`, and `email_resend`. | Design §5.2 |
| Redis | A fast shared store. Throttle counters live here, so every container shares one count. | Design §4, §5.2 |
| Local fallback | If Redis is down, each container uses its own in-memory counter. Limits still apply, but per container. | Design §5.2 |
| Trusted proxy and `X-Forwarded-For` | A load balancer adds the client's IP to a header. We trust that header only from known proxies, so clients cannot fake an IP. | Design §5.2 |
| IP allowlist | Internal networks skip the general throttles. They still need a login. | Design §5.2 |
| Fail open vs fail closed | Fail open: keep serving when a dependency fails. Fail closed: refuse. We fail open and alert. | Design §5.2, plan §4 (decision 12) |

## 6. Data consistency and concurrency

| Concept | What it means | Where |
|---|---|---|
| Transaction (`atomic`) | A group of database changes that all succeed or all roll back. | Design §9 |
| Row lock (`select_for_update`) | Locks rows so two orders cannot take the same last unit. | Design §9, §14 |
| Lock ordering | Always lock rows in the same order (by id). This prevents deadlocks. | Design §9 |
| Conditional update | `UPDATE ... WHERE stock >= qty`. A second guard against overselling. | Design §9 |
| Race condition | Two requests run at the same moment and both see the same stock. Tested with threads. | Design §15, task 05 |
| Append-only ledger | Every stock change is a new row. Nothing is edited or deleted. The counter must equal the sum of rows. | Design §10, task 04 |
| Snapshot | A copy of price, cost, and discount name saved on the order. Later changes do not rewrite old bills. | Design §9, §11 |
| Stateless API | No server-side session. Any container can handle any request, so we can scale out. | Plan §6 |

## 7. Business logic

| Concept | What it means | Where |
|---|---|---|
| Recipe percentages | Each ingredient's share of a batch. The shares must total exactly 100.00. | Task 03, design §7 |
| Cost price | Ingredient cost × percentage × batch size ÷ units per batch. Derived, not stored. | Task 03, design §7 |
| Margin | (Selling price − cost) ÷ selling price × 100. | Task 03, design §7 |
| Discount engine | A pure function that picks one rule per line by priority, then caps the discount at the line total. | Task 05, design §8 |
| Pure function | Takes values in and returns values out, with no database. Easy to test. | Design §1, §8 |
| Threshold rule | `min_order_total` checks the order subtotal before discounts. It is not a discount itself. | Design §8 |

## 8. Database performance

| Concept | What it means | Where |
|---|---|---|
| N+1 queries | One query per row when one query would do. Fixed with `select_related` and `prefetch_related`. | Plan §6, design §7 |
| Query budget test | `assertNumQueries` fails the build if a query count grows with the data. | Design §15, task 07 |
| Connection reuse | `CONN_MAX_AGE` keeps database connections open between requests. | Design §4 |

## 9. Containers and operations

| Concept | What it means | Where |
|---|---|---|
| Docker image | A packaged, repeatable build of the app. | Task 08, design §16 |
| Multi-stage build | Build tools stay in the first stage. The final image is smaller. | Task 08 |
| Non-root user | The app runs as an ordinary user, so a compromise has less reach. | Task 08 |
| Docker Compose | Runs `web`, `db`, `redis`, `cron`, and `mailpit` together. | Task 08, design §16 |
| Compose profile | Services that run only in development, such as Mailpit. | Task 08 |
| Gunicorn | The production web server that runs several worker processes. | Task 08, design §16 |
| Scheduled cleanup (cron) | Runs `flushexpiredtokens` and `expire_idempotency_keys` daily. | Design §5.3 |
| Mailpit / SMTP | Mailpit catches outgoing mail in development. Production uses an SMTP provider. | Task 01, design §5.1 |

## 10. Testing and quality

| Concept | What it means | Where |
|---|---|---|
| Unit test | Tests one pure function. No database. | Tasks, design §15 |
| Service test | Tests business logic with the database. | Tasks, design §15 |
| API test | Sends HTTP requests and checks status codes and bodies. | Tasks, design §15 |
| Mocking | Replaces a real dependency with a stand-in, for example a database that is "down". | Task 01 (health test) |
| Time-travel test | `time-machine` moves the clock, to test expiry and timezone edges. | Tasks 02, 05 |
| Property-based test | `hypothesis` generates many inputs and checks a rule holds for all of them. | Task 05 (T5-10) |
| Permission matrix | A table of roles × endpoints with the expected status for each. | Plan §5, task 07 |
| Route declaration test | Fails if any route lacks declared permission codes. | Design §15, task 07 |
| Static analysis | `ruff` checks style and common errors. `bandit` checks security patterns. | Plan §2, task 07 |
| Dependency audit | `pip-audit` reports known vulnerabilities in packages. | Plan §2, task 07 |
| Coverage | Share of code run by tests. Our target is 85% on services and pure modules. | Task 07 |
| CI | A pipeline (GitHub Actions) runs tests and scans on every push. | Task 07 |

## 11. Process and documentation

| Concept | What it means | Where |
|---|---|---|
| Feature branch | One branch per task (for example `feature/catalog`), merged when the task is done. | `tasks/README.md` |
| Incremental commits | Small commits with clear messages, not one big commit. | `tasks/README.md` |
| Requirement traceability | Each requirement maps to plan, design, and task. | `requirement.md`, plan §11 |
| Postman collection | Saved API requests for each role, runnable end to end. | Task 09 |
| OpenAPI schema | A machine-readable API description, generated from the code. Optional. | Task 09 |
| AI artifacts | Prompt log and design notes showing how AI tools were used. | Task 09 |

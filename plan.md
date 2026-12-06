# Bakery Management Application: Implementation Plan

This plan covers the backend-only Bakery Management Application described in the assignment document. It records the approach, the design decisions (including the ones where the brief is open to interpretation), the security and scalability measures, and the order of work. The assignment asks for this file at the repository root as `plan.md`.

## 1. Scope

**Admin**
- Add ingredients (e.g. milk, eggs).
- Create bakery items (cakes, cupcakes, muffins) from ingredients in the catalog, with a percentage for each ingredient.
- View item details: ingredient percentages, cost price, selling price.
- Manage inventory.
- Configure the Django Admin for master data and configuration.

**Customer**
- Register and log in.
- List available products.
- Place an order and receive a bill.
- View their own order history only.

**Must-haves**
- Token authentication (JWT) with role-based permissions. Customers cannot reach admin APIs.
- Django Admin configuration.
- Docker setup.
- One additional feature. This plan implements **discount rules**. Best-selling product is noted as a fallback.
- Automated tests: unit, inventory, and API.
- README, Postman collection, `plan.md`, and `ai-artifacts/`.

**Non-functional goals (added in this revision)**
- *Security:* default-deny access, server-side price and role control, throttling, idempotent order placement, hardened settings and container, dependency and static scanning, and an audit trail for stock changes.
- *Scalability:* stateless API, indexed queries, paginated lists, an append-only stock ledger, query-count control, and a documented path to caching, read replicas, and background jobs.

## 2. Technology Choices

| Concern | Choice | Reason |
|---|---|---|
| Framework | Django 5.x + Django REST Framework | Preferred by the brief; Django Admin comes built in. |
| Auth | `djangorestframework-simplejwt` with rotation and blacklist | Standard JWT, with short-lived access tokens and rotating refresh tokens. |
| Database | SQLite for local development, PostgreSQL in Docker | Both are allowed. Postgres gives proper row locking and is the production target. |
| Throttling and cache | Redis (Django cache backend), shared by all containers | Rate limits must be global, not per container. |
| Email | Mailpit in development, SMTP provider in production | Mailpit catches mail locally without sending it to real people. |
| Server | gunicorn behind the Docker container | Production-style process model with configurable workers. |
| Static analysis and deps | `bandit`, `pip-audit` | Catches common Python security issues and vulnerable dependencies. |
| Tests | Django's test runner (`manage.py test`) | No extra dependency; the brief accepts it. |
| Config | `django-environ` or plain `os.environ` with a `.env.example` | Keeps secrets out of the repo. |
| API docs | Postman collection (exported JSON) plus README examples | Brief prefers Postman. |

## 3. Domain Model

```
User (AbstractUser)
  role: ADMIN | CUSTOMER | SERVICE (role is never accepted from public registration)
  email_verified (bool)            (unverified customers cannot place orders)
  failed_login_count (int), failed_login_at, locked_until (nullable datetime)

Ingredient
  name (unique), unit (g, ml, piece), cost_per_unit (Decimal), stock_quantity (Decimal >= 0),
  is_active

BakeryItem (product)
  name (unique), category (cake | cupcake | muffin | other), description,
  batch_size (Decimal, in the ingredient base unit), units_per_batch (int > 0),
  selling_price (Decimal >= 0), stock_quantity (int >= 0, finished goods),
  is_active (soft delete; hard delete is blocked once the item has orders)

RecipeLine
  bakery_item (FK), ingredient (FK), percentage (Decimal 0.01-100)
  UNIQUE(bakery_item, ingredient)

InventoryMovement   (append-only ledger)
  target_type (ITEM | INGREDIENT), bakery_item (nullable FK), ingredient (nullable FK),
  delta (Decimal, non-zero), reason (RESTOCK | ADJUSTMENT | ORDER | CANCEL_REVERSAL),
  order (nullable FK), actor (FK User, nullable for system), created_at (UTC)
  CHECK: exactly one of bakery_item / ingredient is set

DiscountRule
  name, is_active, discount_type (PERCENT | FIXED), value (Decimal),
  applies_to (ALL | CATEGORY | ITEM), category (nullable), bakery_item (nullable FK),
  min_quantity (int, default 1), min_order_total (Decimal, default 0),
  valid_from, valid_until (nullable dates, in BUSINESS_TIMEZONE), priority (int)

Order
  customer (FK User), created_at (UTC), status (PLACED | CANCELLED),
  idempotency_key (nullable, UNIQUE per customer; cleared after 24 hours, order kept),
  subtotal, discount_total, grand_total, total_cost (Decimal)

OrderLine
  order (FK), bakery_item (FK, PROTECT), quantity (int, 1-100),
  unit_price (snapshot), line_discount (snapshot), line_total,
  unit_cost (snapshot), line_cost (snapshot), rule_name (snapshot)

Bill: a read-only view of an Order (no separate table). It is rendered from the stored snapshots.
```

**Constraints**
- Recipe percentages for each item must sum to exactly `100.00`. The check runs in the serializer and in `Model.clean()`, and the API returns a validation error otherwise.
- Each recipe has at least one line; percentages are greater than zero; ingredient lines are unique per item.
- `quantity` is between 1 and 100 per line, and an order has at most 50 lines. These caps are configurable.
- `stock_quantity >= 0` is enforced by a database `CheckConstraint` on every stock column.
- Price and discount values are stored as `Decimal` with fixed precision, never `float`.
- Order lines store price snapshots so that later price or discount changes do not alter historical bills.
- `OrderLine.bakery_item` uses `on_delete=PROTECT`, so a product with order history cannot be deleted. It can only be deactivated.

**Indexes**
- `Order(customer_id, created_at)`: order history for a customer, newest first.
- `Order(customer_id, idempotency_key)` unique where the key is not null.
- `OrderLine(order_id)` and `OrderLine(bakery_item_id)`: bill rendering and future best-seller aggregation.
- `BakeryItem(is_active, category)`: product listing.
- `DiscountRule(is_active, valid_from, valid_until)`: active rule lookup.
- `InventoryMovement(bakery_item_id, created_at)` and `InventoryMovement(ingredient_id, created_at)`: stock history.

**Cost price (derived, not stored)**

For a batch of `batch_size` base units, the batch cost is the sum over recipe lines of `ingredient.cost_per_unit × (percentage / 100) × batch_size`. The cost price per item is the batch cost divided by `units_per_batch`. This follows directly from the percentage-based recipe in the brief.

## 4. Key Design Decisions

1. **What an order deducts from inventory.** The brief is ambiguous: it says "manage inventory" and "a successful order deducts the correct quantities". I plan to deduct **finished bakery item stock** on each order, since customers buy items, not raw milk. Ingredient stock is tracked separately, and admins restock it. Recipe percentages do not give absolute quantities by themselves, so the batch definition in section 3 is what makes ingredient-based deduction possible later. If the reviewer expects ingredient deduction, the same service can be extended: each order would deduct `batch_size × pct / 100 ÷ units_per_batch` per unit from each ingredient. This is listed as an open question in section 13.
2. **Stock safety.** Order placement runs in `transaction.atomic()` and locks the affected `BakeryItem` rows with `select_for_update()`, ordered by primary key to avoid deadlocks. If any line has insufficient stock, the whole order is rejected and nothing changes.
3. **Stock ledger.** Every stock change writes an `InventoryMovement` row in the same transaction as the counter update. The counter (`stock_quantity`) stays as the fast read path. The ledger is the audit trail and the source for reports. A test asserts that the counter always equals the sum of its ledger deltas.
4. **Discount engine.** Discount rules are evaluated per order line first (item and category matching, `min_quantity`, validity dates). Within each line, the highest-priority matching rule applies, and stacking is off by default. `min_order_total` is a **threshold, not a discount**: a rule with a minimum order total only applies to lines when the order's pre-discount subtotal reaches that threshold. The rule logic lives in a pure Python module (`discounts.py`), which makes it easy to unit test without the database.
5. **Authorization.** The default DRF permission is `IsAuthenticated` (default-deny). A custom permission `IsAdminRole` checks `user.role == ADMIN` for admin endpoints. Customer endpoints scope querysets to `request.user`. For another customer's order, the API returns **404**, not 403, so it does not reveal that the order exists.
6. **Error format.** A custom DRF exception handler returns one shape for every error:
   ```json
   {"error": {"code": "insufficient_stock", "message": "...", "details": {...}}}
   ```
   Status codes: 400 validation, 401 unauthenticated, 403 wrong role, 404 not found or not owned, 409 stock conflict or idempotency conflict, 429 throttled. Stack traces are never returned.
7. **Money.** `Decimal` everywhere. Rounding to 2 decimal places happens once per line, with `ROUND_HALF_UP`. The server computes every price; the client never sends a price.
8. **Admin panel.** Ingredients, bakery items with inline recipe lines, discount rules, inventory movements (read-only), orders (read-only), and users. Recipe validation is also enforced in the admin form. Access requires `is_staff` **and** `role == ADMIN`; customers who try to log in to the Django Admin are refused.
9. **Idempotent order placement.** `POST /orders/` accepts an `Idempotency-Key` header. Replaying the same key from the same customer returns the original order (200) without deducting stock again. Reusing a key with a different payload returns 409.
10. **Business timezone for discount dates.** Timestamps are stored in UTC. Discount `valid_from` and `valid_until` are calendar dates interpreted in `BUSINESS_TIMEZONE` (`Asia/Kolkata` by default), so a promotion ends at the same local time for every customer.
11. **Cost snapshots.** Each order line stores the unit cost and line cost at the time of sale. Margin reports use these values, so later ingredient price changes do not rewrite history. Customers never see cost fields.
12. **Login protection without a Redis dependency.** Throttles use Redis when it is available and a per-container limiter when it is not. Account lockout is stored in the database. Login stays protected during a Redis outage, and the outage does not block legitimate users.

## 5. Security Measures

These are built into the milestones in section 10, not added later.

**Authentication and sessions**
- Access tokens expire after 15 minutes. Refresh tokens expire after 7 days.
- `ROTATE_REFRESH_TOKENS = True` and `BLACKLIST_AFTER_ROTATION = True`, so a stolen refresh token stops working after one use.
- Logout blacklists the refresh token. Expired and blacklisted tokens are removed daily by `flushexpiredtokens` (section 5, expiry and cleanup).
- Passwords use Django's validators, with a minimum length of 12.
- Login and registration are throttled per IP (see below). Login errors use one generic message and do not reveal whether an email or username exists.
- Account lockout: 5 failed logins within 15 minutes lock the account for 15 minutes. Counters are stored in the database, so lockout works during a Redis outage and across containers. A locked account gets the same generic 401 as a wrong password. The owner receives an email when a lock starts.

**Authorization**
- Default-deny: `DEFAULT_PERMISSION_CLASSES = [IsAuthenticated]`. Public endpoints opt in explicitly.
- Role is set only by admins. The registration serializer ignores or rejects any `role` field, and `PATCH` on users cannot change role through the API.
- Object-level checks on every customer resource, and querysets are filtered by owner so that a guessed ID returns 404.
- Unverified customers hold only `users.view_self` and the resend action, so they can read their profile but not place orders.

**Input handling**
- Serializers use explicit `fields` lists. Unknown fields are rejected, not silently accepted.
- String length limits on every text field. Quantity, line count, and price caps as listed in section 3.
- All SQL goes through the ORM. No raw queries built from input.

**Abuse prevention**
- Redis-backed throttling, shared by every container. Per-IP limits use the resolved client IP.
  - `ip`: 300 per minute per IP, on every request, authenticated or not. It stops one source from spreading requests across many accounts, and it limits invalid-token floods.
  - `login`: 5 per minute per IP. `register`: 5 per hour per IP. These limit credential stuffing and sign-up abuse.
  - `user`: 300 per minute per account. `orders`: 30 per minute per account. `email_resend`: 3 per hour per account.
  - Throttled requests return 429 with `Retry-After`.
- Internal microservices on an IP allowlist skip the general and order throttles. They never skip the authentication scopes. See the internal services block below.

**Email verification**
- Registration creates an unverified customer and emails a signed link that is valid for 24 hours.
- The registration response is the same whether or not the address already exists, so the API cannot be used to discover registered emails. An existing address receives a notice instead.
- Unverified customers can log in and resend the email. They cannot place orders (`email_not_verified`).
- Resend is limited to 3 per hour per account.
- Development and tests use Mailpit as a local mail catcher, so emails can be inspected in its web UI. Mailpit is a development tool only. Production uses an SMTP provider configured through environment variables.

**Throttling and internal services**
- Throttle counters live in Redis, so every container shares one count. Without this, a limit of 5 per minute becomes 5 per container.
- Redis failure policy: each container falls back to its own in-memory limiter. Every scope stays limited, but the limit is per container. Redis failures raise an alert.
- Allowlisted internal networks skip the general and order throttles only. Authentication scopes always apply.
- The client IP comes from the socket address. `X-Forwarded-For` is read only when the immediate peer is a trusted proxy, and then the rightmost untrusted address is used, so a client cannot spoof its address.
- Shared IPs (offices, mobile carriers) share one per-IP bucket. `ip` is set high for this reason. `login` is the tightest per-IP limit and is the one most likely to affect shared addresses.
- An IP allowlist does not grant data access. Internal services authenticate with a dedicated `SERVICE` account and a JWT, limited to a small permission bundle.

**Expiry and cleanup**
- Expired and blacklisted refresh tokens are removed daily with `flushexpiredtokens`.
- Idempotency keys are cleared after 24 hours by `expire_idempotency_keys`. The order is kept, and only the key is removed. The pre-check also ignores keys older than the window, so a delayed cleanup never changes behaviour.
- Email verification links expire by signature age, so there is nothing to store or clean up.
- Throttle counters expire through their Redis TTL.
- A `cron` service in Docker Compose runs both cleanup commands daily at 03:00 Asia/Kolkata time.

**Settings and deployment**
- `DEBUG = False` in production. `SECRET_KEY`, database credentials, and `ALLOWED_HOSTS` come from environment variables. No secrets in the repo or the image.
- `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, HSTS, `SECURE_CONTENT_TYPE_NOSNIFF`, and `X_FRAME_OPTIONS = "DENY"` are set in the production settings.
- CSRF protection is not needed for the token-based API. It stays enabled for the Django Admin.
- The Django Admin URL is configurable through an environment variable, so it does not sit at the default `/admin/` path in production.
- Optional: second-factor login for admins with `django-otp`. Listed as an extension.

**Container hardening**
- Multi-stage Dockerfile with a slim base image and pinned versions.
- The application runs as a non-root user.
- `.dockerignore` excludes `.env`, `.git`, `.idea`, and the assignment document.
- A `HEALTHCHECK` calls `/healthz/`.

**Auditing and logging**
- Every stock change, price change, and recipe change records the actor and time. Stock changes go through the `InventoryMovement` ledger. Price and recipe changes are logged through `django-simple-history` (or an equivalent audit model).
- Logs never contain passwords, tokens, or full request bodies.

**Supply chain**
- `pip-audit` and `bandit` run in CI and locally, as documented in the README.
- `requirements.txt` pins exact versions.

**Grouped permissions by role**

Permissions are named codes grouped into bundles, and each role is assigned a bundle. Each view declares the codes it needs, and one function checks them, so changing access means editing one file (`accounts/permissions.py`).

Permission codes:

| Group | Code | Meaning |
|---|---|---|
| Products | `products.view_active` | See active items with selling price and availability (no cost data) |
| Catalog | `catalog.manage` | Create and edit ingredients, items, and recipes; includes cost data |
| Inventory | `inventory.view` | See stock levels and the low-stock summary |
| Inventory | `inventory.adjust` | Restock or adjust stock (writes a ledger row) |
| Inventory | `inventory.view_ledger` | Read stock movement history |
| Discounts | `discounts.manage` | Create, edit, and delete discount rules |
| Orders | `orders.place` | Place an order and receive a bill |
| Orders | `orders.view_own` | See own orders and bills |
| Orders | `orders.view_all` | Read any customer's orders and bills (read-only) |
| Users | `users.view_self` | Read and update own profile (never role) |
| Users | `users.manage` | List, view, and deactivate users; role changes stay in Django Admin for superusers |
| Reports | `reports.view_sales` | Best-seller and sales reports |
| Django Admin | `admin_site.access` | Log in to the Django Admin site |

Role bundles:

| Role | Codes |
|---|---|
| CUSTOMER | `products.view_active`, `orders.place`, `orders.view_own`, `users.view_self` |
| ADMIN | All codes above except `products.view_active`, `orders.place`, and `orders.view_own` (admins use the admin endpoints) |

Admins manage the business and do not place customer orders, so `orders.place` stays with customers only.

Endpoint to code mapping and expected results:

| Endpoint | Required code | Anonymous | Customer | Admin |
|---|---|---|---|---|
| `GET /products/` | `products.view_active` | 401 | 200 (no cost fields) | 403 (use admin endpoints) |
| `POST /orders/` | `orders.place` | 401 | 201 | 403 |
| `GET /orders/` and `GET /orders/{id}/` | `orders.view_own` | 401 | 200 own, 404 others | 403 |
| `GET /admin/orders/` | `orders.view_all` | 401 | 403 | 200 |
| `POST /admin/bakery-items/` | `catalog.manage` | 401 | 403 | 201 |
| `GET /admin/inventory/` | `inventory.view` | 401 | 403 | 200 |
| `POST /admin/bakery-items/{id}/stock/` | `inventory.adjust` | 401 | 403 | 200 |
| `GET /admin/inventory/movements/` | `inventory.view_ledger` | 401 | 403 | 200 |
| `PATCH /admin/discount-rules/{id}/` | `discounts.manage` | 401 | 403 | 200 |
| `GET /admin/reports/best-sellers/` | `reports.view_sales` | 401 | 403 | 200 |
| `GET /auth/me/` (profile) | `users.view_self` | 401 | 200 | 200 |

Access rules:
1. **Default deny.** A view with no declared codes is refused. A test fails if any registered route lacks a declaration.
2. **Customers never receive** `catalog.manage`, any `inventory.*` code, `discounts.manage`, `orders.view_all`, `users.manage`, `reports.view_sales`, or `admin_site.access`. This is enforced in the bundle definitions and covered by tests.
3. **Only superusers change roles**, in Django Admin. The API never accepts a role from a client.
4. **Field-level control.** Cost price and ingredient data are returned only to holders of `catalog.manage`. The customer product serializer omits them.
5. **Ownership beats role.** A customer who holds `orders.view_own` still gets 404 for another customer's order, as in section 4.5.
6. **Django Admin.** Access requires `admin_site.access` and `is_staff`. Per-model permissions use Django's own permission system, with groups generated from the same bundle file so the two systems cannot drift apart.

Future option (not in phase 1): split ADMIN into staff sub-groups such as Catalog Manager, Inventory Clerk, and read-only Auditor. Each sub-group would hold a subset of the admin codes. The code structure already supports this, because checks use codes, not role names.

## 6. Scalability Measures

**Built now (small cost, real benefit)**
- **Stateless API.** No server-side session state. JWT means any number of gunicorn workers or containers can serve any request behind a load balancer.
- **Pagination.** Every list endpoint (`/products/`, `/orders/`, admin lists, inventory movements) uses page-number pagination with a default page size of 20 and a maximum of 100.
- **Indexes.** As listed in section 3, matched to the access patterns of order history, product listing, discount lookup, and stock history.
- **Query control.** `select_related` and `prefetch_related` are used for recipe lines, order lines, and bakery items. Tests use `assertNumQueries` on the bill and order-history endpoints, so an N+1 regression fails the build.
- **Short transactions.** Only the stock check, the counter update, and the ledger write happen inside the lock. Pricing and discount calculation are done from data loaded before the lock where that is safe, and bills are not generated in the transaction.
- **Connection reuse.** `CONN_MAX_AGE` is set, so connections to Postgres are reused across requests.
- **Health endpoint.** `/healthz/` checks database connectivity for load balancers and container orchestrators.
- **Gunicorn workers** are set from an environment variable, with a documented formula (2 × CPU + 1).
- **UTC storage.** All timestamps are stored in UTC and converted at the presentation layer.

**Designed, documented, and not built (roadmap)**
- **Caching.** Product listing and product detail can be cached in the same Redis instance that serves throttles, with invalidation on admin update. This is the first thing to add when product reads dominate.
- **Read replicas.** Order history and reports can be routed to a replica. The ORM database router makes this a configuration change.
- **Connection pooling.** PgBouncer in front of Postgres once the number of containers grows.
- **Background work.** Best-seller aggregation, report generation, and email receipts would move to a queue (Celery or RQ). The synchronous order path stays fast because it does not wait on them.
- **Aggregate tables.** Daily sales totals per item, refreshed by a scheduled job, instead of summing order lines on every report request.
- **Horizontal scaling and observability.** A Kubernetes deployment with a horizontal pod autoscaler, plus error tracking (Sentry) and metrics (Prometheus).
- **Multi-branch or multi-tenant stock.** The ledger and stock fields would gain a location key. This is not needed for the brief.

## 7. API Design

Base path: `/api/v1/`

**Auth (public, throttled)**
- `POST /auth/register/`: customer registration. Ignores any submitted `role`.
- `POST /auth/token/`: obtain access and refresh tokens.
- `POST /auth/token/refresh/`: rotates the refresh token.
- `POST /auth/token/blacklist/`: logout.
- `GET, PATCH /auth/me/`: own profile (`users.view_self`). The role field is never writable.

**Health (public)**
- `GET /healthz/`

**Admin (role = ADMIN)**
- `GET, POST /admin/ingredients/`
- `GET, PATCH /admin/ingredients/{id}/`
- `GET, POST /admin/bakery-items/`: create with nested recipe lines.
- `GET, PATCH /admin/bakery-items/{id}/`: detail includes percentages, cost price, selling price, and margin.
- `PUT /admin/bakery-items/{id}/recipe/`: replace recipe lines (validates 100%).
- `GET, POST /admin/discount-rules/`, plus `PATCH` and `DELETE` on `{id}`.
- `POST /admin/bakery-items/{id}/stock/`: adjust finished stock (`{"delta": 10, "reason": "RESTOCK"}`). Writes a ledger row.
- `POST /admin/ingredients/{id}/stock/`: adjust ingredient stock. Writes a ledger row.
- `GET /admin/inventory/`: summary of all item and ingredient stock, with low-stock flags.
- `GET /admin/inventory/movements/`: paginated ledger, filterable by item, ingredient, and date.
- `GET /admin/reports/best-sellers/`: optional, if the best-seller feature is added later.
- `GET /admin/orders/`: read-only list of all orders (`orders.view_all`), filterable by customer and date.

**Customer (role = CUSTOMER)**
- `GET /products/`: active items with selling price and stock availability. No cost or ingredient data.
- `GET /products/{id}/`
- `POST /orders/`: headers `Idempotency-Key` (recommended). Body `{"items": [{"bakery_item": 1, "quantity": 3}]}`. Returns the order and bill (201). A replay returns 200 with the original order.
- `GET /orders/`: own orders only, paginated, newest first.
- `GET /orders/{id}/`: own orders only, otherwise 404.
- `GET /orders/{id}/bill/`: bill view.

Customers must not see cost price or ingredient data. Tests assert that the customer product serializer omits those fields.

**Bill response example**
```json
{
  "order_id": 12,
  "customer": "aman",
  "lines": [
    {"item": "Chocolate Cupcake", "quantity": 6, "unit_price": "45.00",
     "discount": "9.00", "line_total": "261.00"}
  ],
  "subtotal": "270.00",
  "discount_total": "9.00",
  "grand_total": "261.00",
  "created_at": "2026-12-05T10:00:00Z"
}
```

## 8. Project Structure

```
bakery/
├── README.md
├── plan.md
├── requirement.md
├── plan/                    # design.md, concepts.md, tasks/
├── Dockerfile
├── docker-compose.yml
├── .dockerignore
├── .env.example
├── .gitignore
├── requirements.txt
├── manage.py
├── config/                  # settings split: base.py, dev.py, prod.py; urls.py; wsgi.py
├── common/                  # exception handler, pagination, throttles, Decimal helpers, healthz
├── accounts/                # custom User, role, register, permissions
├── catalog/                 # Ingredient, BakeryItem, RecipeLine, cost calculation
├── inventory/               # InventoryMovement ledger, stock services, inventory endpoints
├── discounts/               # DiscountRule model, discounts.py engine
├── orders/                  # Order, OrderLine, placement service, idempotency, bill serializer
├── ai-artifacts/            # prompts log and AI design notes
├── postman/bakery.postman_collection.json
└── tests/                   # or per-app tests/ modules
```

**Responsibility rules**
- Views handle HTTP only.
- Services (`orders/services.py`, `inventory/services.py`) hold business logic and transactions.
- Serializers validate input shape. Model `clean()` enforces invariants such as the 100% recipe sum.
- Nothing outside `inventory/services.py` changes a `stock_quantity` column.

## 9. Testing Plan

Run with `python manage.py test` locally and `docker compose run --rm web python manage.py test` in Docker.

**Unit tests**
- Recipe percentage validation: sums of 99.99, 100, and 100.01 are handled correctly; zero, negative, and duplicate ingredients are rejected; an empty recipe is rejected.
- Cost price and selling price calculation from recipe percentages and batch size.
- Bill totals with multiple products and quantities, including rounding.
- Discount engine: percent versus fixed, category versus item targeting, `min_quantity` and `min_order_total` thresholds, expired and inactive rules, priority selection, and no stacking within a line.

**Inventory tests**
- A successful order deducts exactly the ordered quantities.
- An order rejected for insufficient stock (including a multi-line order where only the last line fails) leaves every stock value and every ledger table unchanged.
- Admin stock adjustments cannot push stock below zero.
- The `stock_quantity` counter equals the sum of its ledger deltas after a sequence of restocks, orders, and adjustments.

**API tests: access control**
- Unauthenticated requests get 401 on protected endpoints.
- Customers get 403 on every `/admin/` endpoint.
- Customers get 404 on another customer's order and bill.
- Customer product responses omit cost fields.
- Registration with `"role": "ADMIN"` creates a customer. Role cannot be changed through the user API.
- A customer account cannot log in to the Django Admin, and a staff user without the ADMIN role cannot either.

**API tests: authentication**
- Registration, login, and token refresh work.
- A rotated refresh token cannot be reused. A blacklisted refresh token is rejected.
- An expired or malformed access token gets 401.
- Login with a wrong password returns the same generic error as an unknown username.

**API tests: input and abuse**
- Unknown fields in a request body are rejected with 400.
- A client-supplied price is ignored; the bill uses the server price.
- Quantity above the cap, zero, and negative quantities are rejected.
- Exceeding the throttle limit returns 429 with `Retry-After`.

**API tests: idempotency**
- Replaying an order with the same `Idempotency-Key` returns the original order and deducts stock only once.
- Reusing a key with a different payload returns 409.

**API tests: email verification**
- Registration with an existing email returns the same response shape as a new one, and sends the notice email.
- A valid token verifies the account. An expired or tampered token is rejected.
- An unverified customer cannot place an order (403 `email_not_verified`) but can resend the email.
- A fourth resend within an hour returns 429.

**API tests: throttles and internal allowlist**
- Limits are shared across two app instances (Redis-backed test, run in Docker Compose).
- The `ip` limit counts requests from one address across different accounts, and it counts requests with invalid tokens.
- `login` and `register` limits apply per address, even when the username or email changes.
- A request from an allowlisted IP skips the order throttle but still needs a valid token.
- A public IP sending a spoofed `X-Forwarded-For` header does not get the bypass.
- Login throttling still applies to allowlisted IPs.
- With Redis stopped, login is still throttled by the local limiter, and order placement still works (manual check in Compose).

**Account lockout**
- Five failures from different IPs lock the account. The correct password is refused until the lock expires.
- The lock expires after 15 minutes. A successful login resets the counter.
- A locked account gets the same generic 401 as a wrong password.

**Expiry and time tests**
- An idempotency key older than the window is cleared, the order remains, and a replay creates a new order.
- The cleanup command removes expired blacklisted tokens.
- A discount valid until today in Asia/Kolkata applies at 23:30 IST and is inactive at 00:30 IST the next day (time-travel test).
- The cost snapshot on a past order does not change after an ingredient price update.
- A customer bill has no cost fields. The admin order list shows line cost.

**API tests: data and queries**
- Pagination returns the expected page size and respects the maximum.
- Bill and order-history endpoints stay within a fixed query count (`assertNumQueries`).
- A product with order history cannot be hard-deleted.

**Concurrency test (stretch)**
- Two threads ordering the last unit: exactly one succeeds. This runs only on PostgreSQL and is marked to skip on SQLite.

## 10. Milestones and Commit Plan

Commits are small, imperative, and grouped by subtask. Each task has its own branch. The branches are stacked in dependency order, so each one builds on the previous one and the last branch holds the whole project:

`chore/bootstrap` → `feature/accounts` → `feature/catalog` → `feature/inventory` → `feature/orders` → `feature/django-admin` → `test/suite-hardening` → `chore/docker` → `docs/readme-postman`

| # | Task | Branch (as built) | Work | Output |
|---|---|---|---|---|
| 1 | 01 | `chore/bootstrap` | Django project, DRF, settings split, `.gitignore`, pinned requirements, Redis cache configuration, error shape, pagination, `/healthz/` | Runnable project |
| 2 | 02 | `feature/accounts` | Custom User (role, email_verified, lockout fields), register, email verification (Mailpit in development), JWT with rotation and blacklist, password validators, permission codes and role bundles, `SERVICE` role, Redis-backed throttles with local fallback, per-IP middleware, internal allowlist, account lockout | Auth working and hardened |
| 3 | 03 | `feature/catalog` | Ingredient, BakeryItem, RecipeLine, shared recipe validator, pure costing, admin and public APIs, `seed_demo` | Recipes validated at 100% |
| 4 | 04 | `feature/inventory` | `InventoryMovement` ledger, `adjust_stock` (the only stock writer), stock endpoints, summary, movement history | Auditable stock |
| 5 | 05 | `feature/orders` | Discount rules and pure engine (first commits on this branch), business-timezone dates, order placement with locking and idempotency, cost snapshots, bills, history, admin orders, key cleanup command | Discounts and ordering |
| 6 | 06 | `feature/django-admin` | Admin access rule, user admin, admin login lockout, inline recipes, Restock action through the ledger, read-only orders and movements | Admin panel |
| 7 | 07 | `test/suite-hardening` | Route declaration check, permission matrix, pagination and query budgets, log redaction, bandit and pip-audit, coverage, GitHub Actions | Full test suite and CI |
| 8 | 08 | `chore/docker` | Multi-stage Dockerfile, non-root user, `HEALTHCHECK`, Compose with Postgres, Redis, Mailpit (dev profile), cron service, production overrides | Hardened container |
| 9 | 09 | `docs/readme-postman` | README, finalised Postman collection, `ai-artifacts/`, final `plan.md` pass, demo script | Documentation |

Planned branches that were folded into others: `feature/discounts` (into `feature/orders`), `feature/pagination-and-healthz` (into tasks 01 to 06), `chore/security-scan` (into `test/suite-hardening`), and `docs/plan` (into `docs/readme-postman`).

Not built: audit history for prices and recipes (`django-simple-history`). The stock ledger is the only audit trail. See section 12.

## 11. Requirement Traceability

Each item in the assignment, with the code that covers it and the tests that check it. Test IDs are in `plan/tasks/`.

| Assignment requirement | Code | Tests |
|---|---|---|
| Admin adds ingredients such as milk and eggs | `catalog/views.py` `IngredientAdminViewSet` | T3-12, Postman `Catalog (admin)` |
| Admin creates bakery items from catalog ingredients | `catalog/serializers.py` `BakeryItemAdminSerializer` | T3-11, T3-13, T3-19 |
| Admin views percentages, cost price, selling price | `catalog/costing.py`, `BakeryItemAdminSerializer` | T3-07 to T3-10, T3-13 |
| Recipe percentages must total 100% | `catalog/validators.py` (API and admin) | T3-01 to T3-06, T3-17, T6-05, T6-06 |
| Admin manages inventory | `inventory/services.py`, `inventory/views.py` | T4-01 to T4-12 |
| Customer registers and logs in | `accounts/views.py`, `accounts/serializers.py` | T2-01 to T2-04, T2-11, T2-12 |
| Customer lists products | `catalog/views.py` `ProductViewSet` | T3-14, T3-15, T3-20 |
| Customer places order and receives bill | `orders/services.py` `place_order`, `orders/bills.py` | T5-12, T5-13, T5-19, T5-33 |
| Customer views own order history | `orders/views.py` `OrderViewSet` | T5-27 to T5-29 |
| Token-based auth with role-based permissions | `accounts/permissions.py` `HasCodes`, simplejwt settings | T2-16 to T2-21, T7-01, T7-02 |
| Customers cannot access admin APIs | `HasCodes` with default deny | T3-16, T4-09, T5-36, T7-02 |
| Django Admin configured for master data | `*/admin.py`, `accounts/admin_site.py` | T6-01 to T6-14 |
| Docker setup | `Dockerfile`, `docker-compose.yml`, `scripts/` | Startup checks without Docker (T8-01 to T8-11 need Docker) |
| One additional feature (discount rules) | `discounts/` | T5-01 to T5-11, T5-32, T5-35, T5-36 |
| Unit tests: recipe percentages, multi-product bills, feature logic | `catalog/tests/`, `orders/tests/`, `discounts/tests/` | T3-01 to T3-10, T5-12, T5-01 to T5-11 |
| Inventory tests: deduction and rejected order | `inventory/tests/`, `orders/tests/test_services.py` | T4-05, T5-13, T5-14 |
| API tests: customers blocked from admin, no cross-customer history | `common/tests/test_hardening.py`, `orders/tests/test_api.py` | T7-02, T5-27 |
| Schema design (models, relationships, constraints) | `*/models.py`, migrations | T4-04, T5-34, check constraints in section 3 |
| API structure, formats, error handling | `common/exceptions.py`, `common/pagination.py` | T1-03 to T1-06, T7-03 |
| Code organization | One app per domain (section 8) | Route declaration test T7-01 |
| README, Postman collection | `README.md`, `postman/` | Postman run per task with newman |
| Git usage: clear messages, branches, incremental commits | Section 10 | `git log` |
| `plan.md` | This file | |
| Email verification after registration | `accounts/email.py`, `VerifyEmailView` | T2-05 to T2-10, T2-28 |
| Throttling works across containers | Redis cache in `common/throttles.py` and `common/middleware.py` | T2-22 to T2-26; T7-06 is a manual Compose check |
| Login protection survives a Redis outage | Local fallback, `accounts/lockout.py` | T2-13 to T2-15, T2-26, T6-11 |
| Per-IP limit on all requests and per-address login limits | `common/middleware.py`, `LoginThrottle` | T2-22 to T2-25 |
| Cost and discount dates are reliable over time | Cost snapshots on `OrderLine`, `discounts/dates.py` | T5-24, T5-32, T5-35 |
| `ai-artifacts/` with prompts and design notes | `ai-artifacts/` | |
| Be able to explain every part | `plan/concepts.md`, `ai-artifacts/demo-script.md` | |

**Corrections made in earlier revisions**
- Section 4.4 previously described `min_order_total` as a discount step, which had no matching model fields. It is now a threshold condition.
- The Django Admin was not restricted to admin users, and registration could have accepted a role. Both are now covered in sections 4.8 and 5.
- Pagination, throttling, idempotency, the stock ledger, and indexes were missing and are now in sections 3, 5, 6, and 9.

**Changes found while building** (details in `ai-artifacts/reviews/`)
- ADMIN no longer holds `products.view_active`, `orders.place`, or `orders.view_own`, to match the endpoint table in section 5.
- A failed email send no longer fails the request; it is logged and the user can resend.
- Gunicorn's access log drops query strings, so verification tokens are not logged.

## 12. Roadmap (documented, not built)

- Redis caching for product reads.
- Read replicas for order history and reports.
- PgBouncer for connection pooling.
- Celery or RQ for best-seller aggregation, reports, and receipt emails.
- Daily aggregate tables for sales reporting.
- Admin two-factor authentication (`django-otp`).
- Sentry for error tracking, Prometheus for metrics.
- Kubernetes with horizontal autoscaling.
- Multi-location stock.

## 13. Open Questions and Assumptions

1. **Inventory semantics.** Assumed: orders deduct finished item stock, and ingredients are restocked by admins. Confirm with the assignment author if ingredient-level deduction is expected.
2. **Currency and tax.** Not specified in the brief. Assumed: a single currency stored as `Decimal`, no tax; the bill shows subtotal, discounts, and grand total. A tax rate can be added later as a single field. Confirm the currency if the bill should show one.
3. **Cancellations.** Not in scope. The `status` field and `CANCEL_REVERSAL` ledger reason allow adding them without changing the core flow.
4. **Customer creation.** Assumed: customers self-register. Admins are created through `createsuperuser` or the Django Admin by a superuser, with the ADMIN role.
5. **Existing `main.py`.** The folder contains a PyCharm template `main.py` and an `.idea/` directory. The plan assumes `main.py` is removed once the Django project is scaffolded. This is not done automatically.
6. **Discount stacking.** Assumed: one discount per line, highest priority wins. Stacking is a possible extension.
7. **Throttle and cap values.** The numbers in sections 5 and 3 are reasonable defaults and are configurable through settings.
8. **Internal service identity.** Assumed: each internal microservice gets its own `SERVICE` user with a small bundle. Confirm the list of services and what each needs to read.
9. **Allowlisted networks.** Assumed: private ranges (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`). Confirm the actual network ranges for the internal services.
10. **Business timezone.** Assumed: `Asia/Kolkata`. Confirm that discount dates should follow this zone.
11. **Lockout policy.** Assumed: 5 failures in 15 minutes, 15-minute lock. Confirm the thresholds, and whether admin accounts need stricter values.
12. **Per-IP rates.** Assumed: `ip` 300 per minute, `login` 5 per minute. Confirm both, including whether offices or carrier NAT need a higher `login` limit.

## 14. Definition of Done

- All must-haves in section 1 are implemented and demonstrable.
- Every security measure in section 5 that is marked for the current milestones is in place and tested.
- `docker compose up` starts the app, database, Redis, and Mailpit, and `/healthz/` responds.
- A new account receives its verification email in Mailpit's web UI.
- `python manage.py test` and the Docker test command both pass.
- `bandit` and `pip-audit` run clean, or any accepted findings are documented in the README.
- README covers setup, environment variables, API examples, test commands, and scan commands.
- Postman collection covers admin, customer, and auth flows, and the error cases.
- Git history shows incremental commits on named branches.
- `ai-artifacts/` contains the prompts used and design notes.
- The author can explain every module during the follow-up discussion. The sections above are the explanation to rehearse.

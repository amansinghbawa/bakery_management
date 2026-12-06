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
- *Security:* default-deny access, server-side price and role control, idempotent order placement, stock changes through one locked service, and hardened settings and container.
- *Scalability:* stateless API, indexed queries, paginated lists, short locked transactions, and a documented path to caching, read replicas, and background jobs.

## 2. Technology Choices

| Concern | Choice | Reason |
|---|---|---|
| Framework | Django 5.x + Django REST Framework | Preferred by the brief; Django Admin comes built in. |
| Auth | `djangorestframework-simplejwt` | Standard JWT, with short-lived access tokens and a refresh endpoint. |
| Database | SQLite for local development, PostgreSQL in Docker | Both are allowed. Postgres gives proper row locking and is the production target. |
| Server | gunicorn behind the Docker container | Production-style process model with configurable workers. |
| Tests | Django's test runner (`manage.py test`) | No extra dependency; the brief accepts it. |
| Config | `django-environ` or plain `os.environ` with a `.env.example` | Keeps secrets out of the repo. |
| API docs | Postman collection (exported JSON) plus README examples | Brief prefers Postman. |

## 3. Domain Model

```
User (AbstractUser)
  role: ADMIN | CUSTOMER (role is never accepted from public registration)

Ingredient
  name (unique), unit (g, ml, piece), weight_in_gm (Decimal > 0: weight of one unit in
  grams; 1 for g), cost_per_unit (Decimal >= 0, per unit), is_active
  (catalog data for recipes and costing; ingredients carry no stock)

Category
  name (unique, ignoring case). Master data, managed by admins. A category used by an
  item or a discount rule cannot be deleted.

BakeryItem (product)
  name (unique), category (FK Category), description,
  batch_size (Decimal, weight of one batch in grams), units_per_batch (int > 0),
  selling_price (Decimal >= 0), stock_quantity (int >= 0, finished goods),
  is_active (soft delete; hard delete is blocked once the item has orders)

RecipeLine
  bakery_item (FK), ingredient (FK), percentage (Decimal 0.01-100)
  UNIQUE(bakery_item, ingredient)

DiscountRule
  name, is_active, discount_type (PERCENT | FIXED), value (Decimal),
  applies_to (ALL | CATEGORY | ITEM), category (nullable FK), bakery_item (nullable FK),
  min_quantity (int, default 1), min_order_total (Decimal, default 0),
  valid_from, valid_until (nullable dates, in BUSINESS_TIMEZONE), priority (int)

Order
  customer (FK User), created_at (UTC), status (PLACED | CANCELLED),
  idempotency_key (nullable, UNIQUE per customer; honoured for 24 hours, cleared when reused after that),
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
- Percentages are shares of the batch weight. An ingredient measured in ml or pieces states the weight of one unit in grams (`weight_in_gm`; 1 for g), so each line's grams convert into its own unit for costing.
- A piece ingredient must come to a whole number of pieces: its percentage must be the two-place rounding of a whole count (with a 1000 g batch and a 50 g egg: 5.00% for 1 egg, 10.00% for 2). The API error lists the nearest valid percentages, and the Django Admin offers them as a dropdown. A batch size change that would make pieces fractional is rejected.
- An ingredient's unit and weight cannot change while recipes use it.
- `quantity` is between 1 and 100 per line, and an order has at most 50 lines. These caps are configurable.
- `BakeryItem.stock_quantity` cannot go below zero: the column is a positive integer, and `inventory/services.py` rejects any change that would take it below zero.
- Price and discount values are stored as `Decimal` with fixed precision, never `float`.
- Order lines store price snapshots so that later price or discount changes do not alter historical bills.
- `OrderLine.bakery_item` uses `on_delete=PROTECT`, so a product with order history cannot be deleted. It can only be deactivated.

**Indexes**
- `Order(customer_id, created_at)`: order history for a customer, newest first.
- `Order(customer_id, idempotency_key)` unique where the key is not null.
- `OrderLine(order_id)` and `OrderLine(bakery_item_id)`: bill rendering and future best-seller aggregation.
- `BakeryItem(is_active, category)`: product listing.
- `DiscountRule(is_active, valid_from, valid_until)`: active rule lookup.

**Cost price (derived, not stored)**

For a batch of `batch_size` grams, each line weighs `batch_size × percentage / 100` grams, which is `grams ÷ ingredient.weight_in_gm` in the ingredient's own unit (a whole number for pieces). The batch cost is the sum over recipe lines of that amount × `ingredient.cost_per_unit`. The cost price per item is the batch cost divided by `units_per_batch`. For gram ingredients this is `cost_per_unit × (percentage / 100) × batch_size`, directly from the percentage-based recipe in the brief.

## 4. Key Design Decisions

1. **What an order deducts from inventory.** The brief is ambiguous: it says "manage inventory" and "a successful order deducts the correct quantities". I plan to deduct **finished bakery item stock** on each order, since customers buy items, not raw milk. Inventory is therefore the stock counter on each bakery item; ingredient stock is not tracked, because the brief does not need it. Recipe percentages do not give absolute quantities by themselves, so the batch definition in section 3 is what makes ingredient-based deduction possible later. If the reviewer expects ingredient deduction, ingredients would gain a stock column and the same service can be extended: each order would deduct `batch_size × pct / 100 ÷ units_per_batch` per unit from each ingredient. This is listed as an open question in section 13.
2. **Stock safety.** Order placement runs in `transaction.atomic()` and locks the affected `BakeryItem` rows with `select_for_update()`, ordered by primary key to avoid deadlocks. If any line has insufficient stock, the whole order is rejected and nothing changes. Every stock change, from an order or from an admin, goes through `inventory/services.py`, which locks the row and refuses a result below zero.
3. **Discount engine.** Discount rules are evaluated per order line first (item and category matching, `min_quantity`, validity dates). Within each line, the highest-priority matching rule applies, and stacking is off by default. `min_order_total` is a **threshold, not a discount**: a rule with a minimum order total only applies to lines when the order's pre-discount subtotal reaches that threshold. The rule logic lives in a pure Python module (`discounts.py`), which makes it easy to unit test without the database.
4. **Authorization.** The default DRF permission is `IsAuthenticated` (default-deny). A custom permission `IsAdminRole` checks `user.role == ADMIN` for admin endpoints. Customer endpoints scope querysets to `request.user`. For another customer's order, the API returns **404**, not 403, so it does not reveal that the order exists.
5. **Error format.** A custom DRF exception handler returns one shape for every error:
   ```json
   {"error": {"code": "insufficient_stock", "message": "...", "details": {...}}}
   ```
   Status codes: 400 validation, 401 unauthenticated, 403 wrong role, 404 not found or not owned, 409 stock conflict or idempotency conflict. Stack traces are never returned.
6. **Money.** `Decimal` everywhere. Rounding to 2 decimal places happens once per line, with `ROUND_HALF_UP`. The server computes every price; the client never sends a price.
7. **Admin panel.** Ingredients, bakery items with inline recipe lines and a "Restock" action, discount rules, orders (read-only), and users. Recipe validation is also enforced in the admin form. Access requires `is_staff` **and** `role == ADMIN`; customers who try to log in to the Django Admin are refused.
8. **Idempotent order placement.** `POST /orders/` accepts an `Idempotency-Key` header. Replaying the same key from the same customer returns the original order (200) without deducting stock again. Reusing a key with a different payload returns 409.
9. **Business timezone for discount dates.** Timestamps are stored in UTC. Discount `valid_from` and `valid_until` are calendar dates interpreted in `BUSINESS_TIMEZONE` (`Asia/Kolkata` by default), so a promotion ends at the same local time for every customer.
10. **Cost snapshots.** Each order line stores the unit cost and line cost at the time of sale. Margin reports use these values, so later ingredient price changes do not rewrite history. Customers never see cost fields.

## 5. Security Measures

These are built into the milestones in section 10, not added later.

**Authentication and sessions**
- Access tokens expire after 15 minutes. Refresh tokens expire after 7 days; the refresh endpoint returns a new access token.
- Passwords use Django's validators, with a minimum length of 12.
- Registration creates a CUSTOMER and returns 201 with the account. A duplicate email (compared case-insensitively) returns 400. The customer can log in and order straight away.
- Login errors use one generic message and do not reveal whether a username exists.

**Authorization**
- Default-deny: `DEFAULT_PERMISSION_CLASSES = [IsAuthenticated]`. Public endpoints opt in explicitly.
- Role is set only by admins. The registration serializer ignores or rejects any `role` field, and `PATCH` on users cannot change role through the API.
- Object-level checks on every customer resource, and querysets are filtered by owner so that a guessed ID returns 404.

**Input handling**
- Serializers use explicit `fields` lists. Unknown fields are rejected, not silently accepted.
- String length limits on every text field. Quantity, line count, and price caps as listed in section 3.
- All SQL goes through the ORM. No raw queries built from input.

**Expiry**
- Idempotency keys are honoured for `IDEMPOTENCY_WINDOW_HOURS` (24). The order service ignores older keys and clears an expired key when it is reused. The order is kept, and only the key is removed. No background job is needed.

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
- Logs never contain passwords, tokens, or full request bodies. A log filter redacts bearer tokens, JWTs, and password or token values.
- Order lines keep price and cost snapshots, so a bill always shows what was charged.

**Supply chain**
- `requirements.txt` pins exact versions.

**Grouped permissions by role**

Permissions are named codes grouped into bundles, and each role is assigned a bundle. Each view declares the codes it needs, and one function checks them, so changing access means editing one file (`accounts/permissions.py`).

Permission codes:

| Group | Code | Meaning |
|---|---|---|
| Products | `products.view_active` | See active items with selling price and availability (no cost data) |
| Catalog | `catalog.manage` | Create and edit ingredients, items, and recipes; includes cost data |
| Inventory | `inventory.adjust` | Restock or adjust bakery item stock |
| Discounts | `discounts.manage` | Create, edit, and delete discount rules |
| Orders | `orders.place` | Place an order and receive a bill |
| Orders | `orders.view_own` | See own orders and bills |
| Orders | `orders.view_all` | Read any customer's orders and bills (read-only) |
| Users | `users.view_self` | Read and update own profile (never role) |
| Users | `users.manage` | List, view, and deactivate users; role changes stay in Django Admin for superusers |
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
| `GET /admin/ingredients/` | `catalog.manage` | 401 | 403 | 200 |
| `POST /admin/bakery-items/{id}/stock/` | `inventory.adjust` | 401 | 403 | 200 |
| `PATCH /admin/discount-rules/{id}/` | `discounts.manage` | 401 | 403 | 200 |
| `GET /auth/me/` (profile) | `users.view_self` | 401 | 200 | 200 |

Access rules:
1. **Default deny.** A view action with no declared codes is refused by `HasCodes`.
2. **Customers never receive** `catalog.manage`, `inventory.adjust`, `discounts.manage`, `orders.view_all`, `users.manage`, or `admin_site.access`. This is enforced in the bundle definitions and covered by tests.
3. **Only superusers change roles**, in Django Admin. The API never accepts a role from a client.
4. **Field-level control.** Cost price and ingredient data are returned only to holders of `catalog.manage`. The customer product serializer omits them.
5. **Ownership beats role.** A customer who holds `orders.view_own` still gets 404 for another customer's order, as in section 4.4.
6. **Django Admin.** Access requires `admin_site.access` and `is_staff`. Per-model permissions use Django's own permission system, with groups generated from the same bundle file so the two systems cannot drift apart.

Future option (not in phase 1): split ADMIN into staff sub-groups such as Catalog Manager, Inventory Clerk, and read-only Auditor. Each sub-group would hold a subset of the admin codes. The code structure already supports this, because checks use codes, not role names.

## 6. Scalability Measures

**Built now (small cost, real benefit)**
- **Stateless API.** No server-side session state. JWT means any number of gunicorn workers or containers can serve any request behind a load balancer.
- **Pagination.** Every list endpoint (`/products/`, `/orders/`, admin lists) uses page-number pagination with a default page size of 20 and a maximum of 100.
- **Indexes.** As listed in section 3, matched to the access patterns of order history, product listing, and discount lookup.
- **Query control.** `select_related` and `prefetch_related` are used for recipe lines, order lines, and bakery items, so lists do not run one query per row.
- **Short transactions.** Only the stock check and the counter update happen inside the lock. Pricing and discount calculation are done from data loaded before the lock where that is safe, and bills are not generated in the transaction.
- **Connection reuse.** `CONN_MAX_AGE` is set, so connections to Postgres are reused across requests.
- **Health endpoint.** `/healthz/` checks database connectivity for load balancers and container orchestrators.
- **Gunicorn workers** are set from an environment variable, with a documented formula (2 × CPU + 1).
- **UTC storage.** All timestamps are stored in UTC and converted at the presentation layer.

**Designed, documented, and not built (roadmap)**
- **Caching.** Product listing and product detail can be cached, with invalidation on admin update. This is the first thing to add when product reads dominate.
- **Read replicas.** Order history and reports can be routed to a replica. The ORM database router makes this a configuration change.
- **Connection pooling.** PgBouncer in front of Postgres once the number of containers grows.
- **Background work.** Best-seller aggregation and report generation would move to a queue (Celery or RQ). The synchronous order path stays fast because it does not wait on them.
- **Aggregate tables.** Daily sales totals per item, refreshed by a scheduled job, instead of summing order lines on every report request.
- **Horizontal scaling and observability.** A Kubernetes deployment with a horizontal pod autoscaler, plus error tracking (Sentry) and metrics (Prometheus).
- **Multi-branch or multi-tenant stock.** The stock field would gain a location key. This is not needed for the brief.

## 7. API Design

Base path: `/api/v1/`

**Auth (public)**
- `POST /auth/register/`: customer registration. Ignores any submitted `role`.
- `POST /auth/token/`: obtain access and refresh tokens.
- `POST /auth/token/refresh/`: a new access token from a refresh token.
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
- `POST /admin/bakery-items/{id}/stock/`: adjust finished stock (`{"delta": 12}` to restock, a negative delta to correct). A result below zero is 409.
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
├── common/                  # exception handler, pagination, Decimal helpers, log redaction, healthz
├── accounts/                # custom User, role, register, permissions
├── catalog/                 # Ingredient, BakeryItem, RecipeLine, cost calculation
├── inventory/               # stock services and the stock endpoint (no models)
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

Run with `python manage.py test` locally and `docker compose run --rm web python manage.py test --settings=config.settings.test` in Docker. The seven PostgreSQL-only concurrency tests run only with the Docker command.

**Unit tests**
- Recipe percentage validation: sums of 99.99, 100, and 100.01 are handled correctly; zero, negative, and duplicate ingredients are rejected; an empty recipe is rejected.
- Cost price and selling price calculation from recipe percentages and batch size, with ingredients in g, ml, and pieces; piece lines must give whole pieces.
- Bill totals with multiple products and quantities, including rounding.
- Discount engine: percent versus fixed, category versus item targeting, `min_quantity` and `min_order_total` thresholds, expired and inactive rules, priority selection, and no stacking within a line.

**Inventory tests**
- A successful order deducts exactly the ordered quantities.
- An order rejected for insufficient stock (including a multi-line order where only the last line fails) leaves every stock value unchanged.
- Admin stock adjustments cannot push stock below zero.
- Restocks, adjustments, and order deductions combine to the expected stock value.

**API tests: access control**
- Unauthenticated requests get 401 on protected endpoints.
- Customers get 403 on every `/admin/` endpoint.
- Customers get 404 on another customer's order and bill.
- Customer product responses omit cost fields.
- Registration with `"role": "ADMIN"` creates a customer. Role cannot be changed through the user API.
- A customer account cannot log in to the Django Admin, and a staff user without the ADMIN role cannot either.

**API tests: authentication**
- Registration, login, and token refresh work.
- An expired or malformed access token gets 401.
- Login with a wrong password returns the same generic error as an unknown username.

**API tests: input and abuse**
- Unknown fields in a request body are rejected with 400.
- A client-supplied price is ignored; the bill uses the server price.
- Quantity above the cap, zero, and negative quantities are rejected.

**API tests: idempotency**
- Replaying an order with the same `Idempotency-Key` returns the original order and deducts stock only once.
- Reusing a key with a different payload returns 409.

**API tests: registration**
- Registration returns 201 with the account and no password.
- A duplicate email, in any letter case, returns 400 and creates no account.
- A newly registered customer can use customer endpoints straight away.

**Expiry and time tests**
- An idempotency key older than the window can be reused: a replay creates a new order and the old order remains.
- A discount valid until today in Asia/Kolkata applies at 23:30 IST and is inactive at 00:30 IST the next day (time-travel test).
- The cost snapshot on a past order does not change after an ingredient price update.
- A customer bill has no cost fields. The admin order list shows line cost.

**API tests: data and queries**
- Pagination returns the expected page size and respects the maximum, and every list endpoint is paginated.
- A product with order history cannot be hard-deleted.

**Concurrency test (stretch)**
- Two threads ordering the last unit: exactly one succeeds. This runs only on PostgreSQL (the Docker test command) and is marked to skip on SQLite.

## 10. Milestones and Commit Plan

Commits are small, imperative, and grouped by subtask. Each task has its own branch. The branches are stacked in dependency order, so each one builds on the previous one and the last branch holds the whole project:

`chore/bootstrap` → `feature/accounts` → `feature/catalog` → `feature/inventory` → `feature/orders` → `feature/django-admin` → `test/suite-hardening` → `chore/docker` → `docs/readme-postman`

**What each branch holds.** `chore/bootstrap` holds the final development plan (`plan.md`, `requirement.md`, and `plan/` with the design, the concepts, and all nine task breakdowns), the project setup, the configuration, and the common code. It has no domain apps. Each Django app (`accounts`, `catalog`, `inventory`, `discounts`, `orders`) is created in the branch of the task that needs it, together with its `INSTALLED_APPS` entry, so each pull request introduces one app from its first file. The custom user model arrives with `accounts` in task 02, before any database is created. Later branches change only their own task's status and notes in `plan/tasks/`.

| # | Task | Branch (as built) | Work | Output |
|---|---|---|---|---|
| 1 | 01 | `chore/bootstrap` | Final development plan and task breakdowns; Django project, DRF, settings split, `.gitignore`, pinned requirements, common code (error shape, pagination, money rounding, `TimeStampedModel`), `/healthz/`; no domain apps | Final plan and a runnable project |
| 2 | 02 | `feature/accounts` | `accounts` app: custom User (role, unique email), register, JWT login and refresh, password validators, permission codes and role bundles with default deny | Auth working |
| 3 | 03 | `feature/catalog` | `catalog` app: Ingredient, BakeryItem, RecipeLine, shared recipe validator, pure costing, admin and public APIs, `seed_demo` | Recipes validated at 100% |
| 4 | 04 | `feature/inventory` | `inventory` app (no models): `adjust_stock` and `deduct_stock` (the only stock writers), `POST /admin/bakery-items/{id}/stock/` | Safe stock changes |
| 5 | 05 | `feature/orders` | `discounts` and `orders` apps: discount rules and pure engine (first commits on this branch), business-timezone dates, order placement with locking and idempotency, cost snapshots, bills, history, admin orders | Discounts and ordering |
| 6 | 06 | `feature/django-admin` | Admin access rule, user admin, inline recipes, Restock action through the stock service, read-only orders | Admin panel |
| 7 | 07 | `test/suite-hardening` | Permission matrix, pagination check, log redaction, coverage, ruff | Full test suite |
| 8 | 08 | `chore/docker` | Multi-stage Dockerfile, non-root user, `HEALTHCHECK`, Compose with `web` and Postgres, production overrides | Hardened container |
| 9 | 09 | `docs/readme-postman` | README, finalised Postman collection, `ai-artifacts/`, demo script | Documentation |

Planned branches that were folded into others: `feature/discounts` (into `feature/orders`), `feature/pagination-and-healthz` (into tasks 01 to 06), and `docs/plan` (into `chore/bootstrap`, which holds the final plan).

## 11. Requirement Traceability

Each item in the assignment, with the code that covers it and the tests that check it. Test IDs are in `plan/tasks/`.

| Assignment requirement | Code | Tests |
|---|---|---|
| Admin adds ingredients such as milk and eggs | `catalog/views.py` `IngredientAdminViewSet` | T3-12, Postman `Catalog (admin)` |
| Admin creates bakery items from catalog ingredients | `catalog/serializers.py` `BakeryItemAdminSerializer` | T3-11, T3-13, T3-19 |
| Admin views percentages, cost price, selling price | `catalog/costing.py`, `BakeryItemAdminSerializer` | T3-07 to T3-10, T3-13 |
| Recipe percentages must total 100% | `catalog/validators.py` (API and admin) | T3-01 to T3-06, T3-17, T3-23, T3-28, T6-05, T6-06 |
| Admin manages inventory | `inventory/services.py`, `inventory/views.py` | T4-01 to T4-03, T4-05, T4-06, T6-07 |
| Customer registers and logs in | `accounts/views.py`, `accounts/serializers.py` | T2-01 to T2-05, T2-11, T2-12, T2-19 |
| Customer lists products | `catalog/views.py` `ProductViewSet` | T3-14, T3-15, T3-20 |
| Customer places order and receives bill | `orders/services.py` `place_order`, `orders/bills.py` | T5-12, T5-13, T5-19, T5-33 |
| Customer views own order history | `orders/views.py` `OrderViewSet` | T5-27, T5-28 |
| Token-based auth with role-based permissions | `accounts/permissions.py` `HasCodes`, simplejwt settings | T2-11, T2-18 to T2-21, T7-02 |
| Customers cannot access admin APIs | `HasCodes` with default deny | T3-16, T5-36, T7-02 |
| Django Admin configured for master data | `*/admin.py`, `accounts/admin_site.py` | T6-01 to T6-07, T6-09, T6-10, T6-12, T6-19 to T6-22 |
| Docker setup | `Dockerfile`, `docker-compose.yml`, `scripts/` | Startup checks without Docker (T8-01 to T8-11 need Docker) |
| One additional feature (discount rules) | `discounts/` | T5-01 to T5-11, T5-32, T5-35, T5-36 |
| Unit tests: recipe percentages, multi-product bills, feature logic | `catalog/tests/`, `orders/tests/`, `discounts/tests/` | T3-01 to T3-10, T5-12, T5-01 to T5-11 |
| Inventory tests: deduction and rejected order | `inventory/tests/`, `orders/tests/test_services.py` | T4-05, T5-13, T5-14 |
| API tests: customers blocked from admin, no cross-customer history | `common/tests/test_hardening.py`, `orders/tests/test_api.py` | T7-02, T5-27 |
| Schema design (models, relationships, constraints) | `*/models.py`, migrations | T3-19, T5-34, check constraints in section 3 |
| API structure, formats, error handling | `common/exceptions.py`, `common/pagination.py` | T1-03 to T1-06, T7-03 |
| Code organization | One app per domain (section 8) | Per-app test modules |
| README, Postman collection | `README.md`, `postman/` | Postman run per task with newman |
| Git usage: clear messages, branches, incremental commits | Section 10 | `git log` |
| `plan.md` | This file | |
| Cost and discount dates are reliable over time | Cost snapshots on `OrderLine`, `discounts/dates.py` | T5-24, T5-32, T5-35 |
| `ai-artifacts/` with prompts and design notes | `ai-artifacts/` | |

**Corrections made in earlier revisions**
- Section 4.3 previously described `min_order_total` as a discount step, which had no matching model fields. It is now a threshold condition.
- The Django Admin was not restricted to admin users, and registration could have accepted a role. Both are now covered in sections 4.7 and 5.
- Pagination, idempotency, and indexes were missing and are now in sections 3, 5, 6, and 9.

## 12. Roadmap (documented, not built)

Scaling and operations, for when load requires them:

- Caching for product reads.
- Read replicas for order history and reports.
- PgBouncer for connection pooling.
- Celery or RQ for best-seller aggregation and reports.
- Daily aggregate tables for sales reporting.
- Rate limiting on `auth/token/` and `auth/register/` (DRF scoped throttles, counted in a shared cache so every gunicorn worker sees the same count, with `NUM_PROXIES` set behind a proxy), and on the Django Admin login. It slows password guessing, the CPU cost of password hashing, bulk sign-ups, and checking which emails have accounts.
- Admin two-factor authentication (`django-otp`).
- Sentry for error tracking, Prometheus for metrics.
- Kubernetes with horizontal autoscaling.
- Multi-location stock.

## 13. Open Questions and Assumptions

1. **Inventory semantics.** Assumed: orders deduct finished item stock, and ingredient stock is not tracked.
2. **Currency and tax.** Not specified in the brief. Assumed: a single currency stored as `Decimal`, no tax; the bill shows subtotal, discounts, and grand total. A tax rate can be added later as a single field. Confirm the currency if the bill should show one.
3. **Cancellations.** Not in scope. The `status` field allows adding them, with `adjust_stock` returning the stock, without changing the core flow.
4. **Customer creation.** Assumed: customers self-register. Admins are created through `createsuperuser` or the Django Admin by a superuser, with the ADMIN role.
5. **Discount stacking.** Assumed: one discount per line, highest priority wins. Stacking is a possible extension.
6. **Cap values.** At most 50 lines per order (configurable through `ORDER_MAX_LINES`) and at most 100 units of one item. The unit cap is a fixed constant, because a database check constraint enforces it.
7. **Business timezone.** Assumed: `Asia/Kolkata`. Confirm that discount dates should follow this zone.

## 14. Definition of Done

- All must-haves in section 1 are implemented and demonstrable.
- Every security measure in section 5 that is marked for the current milestones is in place and tested.
- `docker compose up -d --build` starts the app and the database, and `/healthz/` responds.
- A new customer can register, log in, and place an order straight away.
- `python manage.py test` and the Docker test command both pass.
- `ruff` runs clean and coverage is reported.
- README covers setup, environment variables, API examples, and test commands.
- Postman collection covers admin, customer, and auth flows, and the error cases.
- Git history shows incremental commits on named branches.
- `ai-artifacts/` contains the prompts used and design notes.

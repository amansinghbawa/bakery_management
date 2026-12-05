# Bakery Management Application: Implementation Design

This document describes how the system is built. `plan.md` covers the approach, decisions, and milestones. This file covers the architecture, module boundaries, data flow, key algorithms, and the contracts between components, so the code can be written and reviewed against it.

- Requirements: the assignment document
- Approach and decisions: `plan.md`
- Scope of this file: structure, interfaces, algorithms, and behaviour

## 1. Architecture Overview

The system is a single Django project with a REST API, a Django Admin site, and a PostgreSQL database. It runs as three containers (app, database, and Redis for throttle counters) and is stateless at the application layer.

```mermaid
flowchart LR
    Client["Client<br/>(Postman, curl, front end later)"] -->|HTTPS, JWT| LB["Load balancer<br/>(optional)"]
    LB --> App1["App container<br/>gunicorn + Django"]
    LB --> App2["App container<br/>gunicorn + Django"]
    Staff["Staff browser"] -->|HTTPS, session| App1
    App1 --> DB[("PostgreSQL")]
    App2 --> DB
    App1 --> Cache[("Redis<br/>throttle counters")]
    App2 --> Cache
```

Layers inside each app container:

```mermaid
flowchart TB
    URL["urls.py<br/>routing"] --> View["Views / ViewSets<br/>HTTP only"]
    View --> Perm["Permissions<br/>accounts/permissions.py"]
    View --> Ser["Serializers<br/>input shape, output shape"]
    View --> Svc["Services<br/>orders/services.py<br/>inventory/services.py"]
    Svc --> Disc["Discount engine<br/>discounts/engine.py (pure)"]
    Svc --> Cost["Costing<br/>catalog/costing.py (pure)"]
    Svc --> Models["Models / ORM"]
    Models --> DB[("PostgreSQL")]
```

**Rules**
- Views do not contain business logic. They parse input, call one service, and return a serializer's output.
- Services own transactions and locking. They are the only code that changes stock or creates orders.
- Pure modules (`engine.py`, `costing.py`) take plain values and return plain values. They have no ORM imports, so they are unit-tested without a database.
- Nothing outside `inventory/services.py` writes to a `stock_quantity` column.

## 2. Project Layout

```
bakery/
├── manage.py
├── config/
│   ├── settings/
│   │   ├── base.py          # shared settings, reads env
│   │   ├── dev.py           # SQLite, DEBUG on
│   │   ├── test.py          # test settings
│   │   └── prod.py          # Postgres, secure cookies, HSTS
│   ├── urls.py              # /api/v1/, /admin/ (site path from env), /healthz/
│   └── wsgi.py
├── common/
│   ├── exceptions.py        # custom DRF exception handler and error codes
│   ├── pagination.py        # StandardPagination (page size 20, max 100)
│   ├── middleware.py        # IPRateLimitMiddleware (per-IP limit, runs before auth)
│   ├── throttles.py         # DRF throttles: login, register, user, orders (Redis + local fallback)
│   ├── decimals.py          # quantize helpers, ROUND_HALF_UP
│   ├── health.py            # /healthz/ view
│   └── models.py            # TimeStampedModel (created_at UTC, updated_at)
├── accounts/
│   ├── models.py            # User(role), Role enum
│   ├── permissions.py       # permission codes, ROLE_BUNDLES, has_codes(), HasCodes
│   ├── serializers.py       # RegisterSerializer, UserSerializer (role read-only)
│   ├── lockout.py           # DB-backed lockout: record_failure, record_success, is_locked
│   ├── tests/               # API, service, and permission tests (T2-xx)
│   ├── views.py             # register, login, me
│   └── admin.py
├── catalog/
│   ├── models.py            # Ingredient, BakeryItem, RecipeLine
│   ├── costing.py           # batch_cost(), cost_price(), selling margin (pure)
│   ├── validators.py        # validate_recipe_percentages()
│   ├── serializers.py       # ProductPublicSerializer, BakeryItemAdminSerializer, RecipeSerializer
│   ├── views.py             # admin catalog viewsets, public product list
│   └── admin.py             # ModelAdmin with inline recipe lines
├── inventory/
│   ├── models.py            # InventoryMovement
│   ├── services.py          # adjust_stock(), deduct_for_order() (only stock writers)
│   ├── serializers.py
│   └── views.py             # summary, ledger, stock adjust endpoints
├── discounts/
│   ├── models.py            # DiscountRule
│   ├── engine.py            # compute_discounts() (pure)
│   ├── serializers.py
│   ├── views.py
│   └── admin.py
├── orders/
│   ├── models.py            # Order, OrderLine
│   ├── services.py          # place_order() (transaction, locking, idempotency, cost snapshot)
│   ├── bills.py             # build_bill() from stored snapshots (no recalculation)
│   ├── serializers.py       # OrderCreateSerializer, OrderSerializer, BillSerializer
│   ├── views.py             # customer orders, bill, admin order list
│   └── admin.py             # read-only
├── tests/
│   ├── unit/                # engine, costing, validators, bills
│   ├── inventory/           # stock deduction, rollback, ledger invariant
│   ├── api/                 # access control, auth, idempotency, pagination, errors
│   └── matrix/              # permission matrix and route declaration check
├── ai-artifacts/
├── postman/
├── scripts/
│   └── entrypoint.sh        # waits for the database, runs migrate, starts gunicorn
├── Dockerfile
├── docker-compose.yml       # web, db, redis
├── docker-compose.prod.yml  # prod settings for web
└── requirements.txt
```

## 3. Data Model

```mermaid
erDiagram
    USER ||--o{ ORDER : places
    ORDER ||--|{ ORDER_LINE : contains
    BAKERY_ITEM ||--o{ ORDER_LINE : "sold as"
    BAKERY_ITEM ||--|{ RECIPE_LINE : "made from"
    INGREDIENT ||--o{ RECIPE_LINE : "used in"
    BAKERY_ITEM ||--o{ INVENTORY_MOVEMENT : "stock change"
    INGREDIENT ||--o{ INVENTORY_MOVEMENT : "stock change"
    ORDER ||--o{ INVENTORY_MOVEMENT : "caused by"
    USER ||--o{ INVENTORY_MOVEMENT : "done by"
    DISCOUNT_RULE }o--o| BAKERY_ITEM : "targets"

    USER {
        int id PK
        string username UK
        string email UK "case-insensitive"
        string role "ADMIN | CUSTOMER"
        bool is_staff
        int failed_login_count
        datetime failed_login_at "nullable"
        datetime locked_until "nullable"
    }
    INGREDIENT {
        int id PK
        string name UK
        string unit
        decimal cost_per_unit
        decimal stock_quantity "CHECK >= 0"
        bool is_active
    }
    BAKERY_ITEM {
        int id PK
        string name UK
        string category
        decimal batch_size
        int units_per_batch
        decimal selling_price "CHECK >= 0"
        int stock_quantity "CHECK >= 0"
        bool is_active
    }
    RECIPE_LINE {
        int id PK
        int bakery_item_id FK
        int ingredient_id FK
        decimal percentage "0.01 to 100"
    }
    ORDER {
        int id PK
        int customer_id FK
        string status
        string idempotency_key "UK per customer, nullable, reusable after 24h"
        string request_hash
        decimal subtotal
        decimal discount_total
        decimal grand_total
        decimal total_cost
        datetime created_at
    }
    ORDER_LINE {
        int id PK
        int order_id FK
        int bakery_item_id FK "PROTECT"
        int quantity "1 to 100"
        decimal unit_price
        decimal line_discount
        decimal line_total
        decimal unit_cost
        decimal line_cost
        string rule_name "snapshot"
    }
    INVENTORY_MOVEMENT {
        int id PK
        string target_type
        int bakery_item_id FK "nullable"
        int ingredient_id FK "nullable"
        decimal delta "non-zero"
        string reason
        int order_id FK "nullable"
        int actor_id FK "nullable"
        datetime created_at
    }
    DISCOUNT_RULE {
        int id PK
        string name
        string discount_type "PERCENT | FIXED"
        decimal value
        string applies_to "ALL | CATEGORY | ITEM"
        string category "nullable"
        int bakery_item_id FK "nullable"
        int min_quantity
        decimal min_order_total
        date valid_from "nullable"
        date valid_until "nullable"
        int priority
        bool is_active
    }
```

**Constraints and indexes** (also listed in `plan.md` section 3)

| Table | Constraint or index | Purpose |
|---|---|---|
| `recipe_line` | UNIQUE(`bakery_item_id`, `ingredient_id`) | One line per ingredient per item |
| `recipe_line` | CHECK `percentage > 0 AND percentage <= 100` | Valid range |
| `bakery_item` | CHECK `selling_price >= 0`, `stock_quantity >= 0`, `units_per_batch > 0` | Data integrity |
| `ingredient` | CHECK `stock_quantity >= 0` | Data integrity |
| `order` | UNIQUE(`customer_id`, `idempotency_key`) WHERE key IS NOT NULL | Idempotent replays; a key past the window is cleared on reuse, order kept |
| `order` | INDEX(`customer_id`, `created_at`) | Order history |
| `order_line` | CHECK `quantity BETWEEN 1 AND 100` | Input cap at the database |
| `order_line` | CHECK `unit_cost >= 0`, `line_cost >= 0` | Cost snapshot integrity |
| `order_line` | INDEX(`order_id`), INDEX(`bakery_item_id`) | Bills and reports |
| `order_line.bakery_item` | ON DELETE PROTECT | No deletion of sold items |
| `inventory_movement` | CHECK exactly one of `bakery_item_id` / `ingredient_id` is set; CHECK `delta <> 0` | Ledger integrity |
| `inventory_movement` | INDEX(`bakery_item_id`, `created_at`), INDEX(`ingredient_id`, `created_at`) | Stock history |
| `discount_rule` | INDEX(`is_active`, `valid_from`, `valid_until`) | Active rule lookup |

**Invariant:** for every bakery item and ingredient, `stock_quantity` equals the sum of `delta` over its ledger rows. A test asserts this after a mixed sequence of operations.

## 4. Configuration

All configuration comes from environment variables. Nothing secret is committed.

| Variable | Default (dev) | Required in prod | Used by |
|---|---|---|---|
| `DJANGO_SECRET_KEY` | dev-only value | yes | settings |
| `DJANGO_DEBUG` | `1` | must be `0` | settings |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | yes | settings |
| `DATABASE_URL` | `sqlite:///db.sqlite3` | yes (Postgres URL) | settings |
| `DJANGO_ADMIN_PATH` | `admin/` | recommended to change | `config/urls.py` |
| `JWT_ACCESS_MINUTES` | `15` | optional | simplejwt |
| `JWT_REFRESH_DAYS` | `7` | optional | simplejwt |
| `ORDER_MAX_LINES` | `50` | optional | orders |
| `ORDER_MAX_QTY_PER_LINE` | `100` | optional | orders |
| `THROTTLE_LOGIN` | `5/min` | optional | throttles |
| `THROTTLE_ORDERS` | `30/min` | optional | throttles |
| `GUNICORN_WORKERS` | `3` | optional | Dockerfile |
| `CONN_MAX_AGE` | `60` | optional | settings |
| `REDIS_URL` | `redis://localhost:6379/1` (Compose builds it) | yes | cache and throttles |
| `IDEMPOTENCY_WINDOW_HOURS` | `24` | optional | idempotency window |
| `INVENTORY_LOW_STOCK_THRESHOLD` | `10` | optional | low-stock flag in the inventory summary |
| `LOGIN_LOCK_THRESHOLD` / `LOGIN_LOCK_MINUTES` | `5` / `15` | optional | account lockout |
| `BUSINESS_TIMEZONE` | `Asia/Kolkata` | yes | discount date rules |
| `RATE_LIMIT_IP_PER_MINUTE` | `300` | optional | per-IP middleware |
| `THROTTLE_USER` | `300/min` | optional | throttles |
| `THROTTLE_REGISTER` | `5/hour` | optional | throttles |
| `LOG_LEVEL` | `INFO` | optional | logging |
| `SECURE_SSL_REDIRECT` / `SECURE_HSTS_SECONDS` | `1` / `31536000` | optional | prod settings |
| `DJANGO_SETTINGS_MODULE` | `config.settings.dev` (image default: prod) | yes | Django |
| `POSTGRES_DB` / `POSTGRES_USER` / `POSTGRES_PASSWORD` | `bakery` / `bakery` / none | yes | Compose builds `DATABASE_URL` |
| `REDIS_PASSWORD` | none | yes | Compose builds `REDIS_URL` |
| `INSTALL_DEV` | `true` | must be `false` | image build (test tools) |
| `DB_WAIT_SECONDS` | `60` | optional | entrypoint |

## 5. Authentication

- **Register:** `POST /api/v1/auth/register/` creates a user with `role = CUSTOMER` and returns 201 with `id`, `username`, and `email`. The serializer has no `role` field, so a submitted role is ignored. Emails are unique, compared without case; a duplicate returns 400 with `email` in the error details. The new customer can log in and order at once.
- **Login:** `POST /api/v1/auth/token/` returns `access` (15 min) and `refresh` (7 days). Failed logins return one generic message.
- **Refresh:** `POST /api/v1/auth/token/refresh/` returns a new access token and a new refresh token. The old refresh token is blacklisted.
- **Logout:** `POST /api/v1/auth/token/blacklist/` blacklists the refresh token.
- **Profile:** `GET` and `PATCH /api/v1/auth/me/`. Only `username` can change; `role` and `email` are read-only.
- **Token claims:** `user_id`, `role`, `exp`, `jti`. The role claim is informational. Authorization re-reads the user's role from the database on each request, so a demoted user loses access immediately after the access token expires (max 15 minutes), and the role check does not trust the token alone.

```python
# accounts/serializers.py (excerpt)
class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True, min_length=MIN_PASSWORD_LENGTH, style={"input_type": "password"}
    )

    class Meta:
        model = User
        # No role field: a submitted role is ignored.
        fields = ["id", "username", "email", "password"]
        read_only_fields = ["id"]

    def validate_email(self, value):
        value = value.lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value
```

```python
# config/settings/base.py (excerpt)
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    "DEFAULT_RENDERER_CLASSES": ("rest_framework.renderers.JSONRenderer",),
    "DEFAULT_PAGINATION_CLASS": "common.pagination.StandardPagination",
    "PAGE_SIZE": 20,
    "EXCEPTION_HANDLER": "common.exceptions.api_exception_handler",
    # The ip limit is middleware (common.middleware.IPRateLimitMiddleware), not a DRF class.
    "DEFAULT_THROTTLE_CLASSES": ("common.throttles.SafeUserThrottle",),
    "DEFAULT_THROTTLE_RATES": {
        "user": env("THROTTLE_USER", default="300/min"),
        "login": env("THROTTLE_LOGIN", default="5/min"),
        "register": env("THROTTLE_REGISTER", default="5/hour"),
        "orders": env("THROTTLE_ORDERS", default="30/min"),
    },
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=env.int("JWT_ACCESS_MINUTES", default=15)),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=env.int("JWT_REFRESH_DAYS", default=7)),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
}

# Shared counters for throttles, so every container sees the same limits.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": env("REDIS_URL", default="redis://localhost:6379/1"),
        "KEY_PREFIX": "bakery",
    },
    "local": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "throttle-fallback",
    },
}
```

### 5.1 Throttling

**Shared counters.** DRF throttles use Django's default cache. The cache is Redis, so every container counts against the same key. Keys are prefixed with `bakery`.

**Scopes**

| Scope | Rate | Key | Applies to |
|---|---|---|---|
| `ip` | 300/min | client IP | every request, before auth |
| `login` | 5/min | client IP | token endpoint |
| `register` | 5/hour | client IP | registration |
| `user` | 300/min | user ID | authenticated requests |
| `orders` | 30/min | user ID | order placement |

**Client IP.** The client IP is the socket address, `REMOTE_ADDR`. `X-Forwarded-For` is set by the client, so it is not trusted; a spoofed header still counts against the real peer.

**Per-IP limits.** `ip` is a middleware (`common/middleware.py`) that runs on every request before authentication, so invalid-token floods are limited too. It stops one source from spreading requests across many accounts, which per-account limits cannot catch. `login` and `register` are tighter per-IP limits for credential stuffing and sign-up abuse.

**NAT trade-off.** Offices and mobile carriers share one IP address. `ip` is set high for this reason. `login` is the limit most likely to affect shared addresses. Account lockout (5.3) covers the opposite pattern: many attempts against one account from many IPs.

**Redis failure policy.** If Redis cannot be reached, the request falls back to a per-process limiter (`local` cache). Every scope stays limited. The effective limit becomes the rate multiplied by the number of containers. The failure is logged at error level and raises an alert.

```python
# common/throttles.py
import logging

from django.core.cache import caches
from redis.exceptions import RedisError
from rest_framework.throttling import SimpleRateThrottle, UserRateThrottle

log = logging.getLogger("throttle")


class SafeThrottleMixin:
    def allow_request(self, request, view):
        try:
            return super().allow_request(request, view)
        except (RedisError, OSError) as exc:  # Redis unreachable
            log.error(
                "throttle backend unavailable; using local limiter",
                extra={"scope": self.scope, "error": str(exc)},
            )
            self.cache = caches["local"]  # per-process fallback
            return super().allow_request(request, view)


class SafeIPThrottle(SafeThrottleMixin, SimpleRateThrottle):
    scope = "ip"

    def get_cache_key(self, request, view):
        # The socket address. X-Forwarded-For is client-controlled, so it is not trusted.
        return self.cache_format % {"scope": self.scope, "ident": request.META["REMOTE_ADDR"]}


class SafeUserThrottle(SafeThrottleMixin, UserRateThrottle):
    scope = "user"


class LoginThrottle(SafeIPThrottle):
    scope = "login"


class RegisterThrottle(SafeIPThrottle):
    scope = "register"


class OrderThrottle(SafeUserThrottle):
    scope = "orders"
```

```python
# common/middleware.py (excerpt)
class IPRateLimitMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        bucket = int(time.time() // WINDOW_SECONDS)
        key = f"ratelimit:ip:{request.META['REMOTE_ADDR']}:{bucket}"
        if _count_hit(key) > settings.RATE_LIMIT_IP_PER_MINUTE:  # local cache if Redis is down
            response = JsonResponse(error_body("throttled", "Too many requests."), status=429)
            response["Retry-After"] = str(WINDOW_SECONDS)
            return response
        return self.get_response(request)
```

### 5.2 Expiry

| Data | Lifetime | How it expires |
|---|---|---|
| Access token | 15 minutes | Token claim `exp` |
| Refresh token | 7 days | Token claim `exp`; rotated tokens are blacklisted |
| Idempotency key | 24 hours | Window check in `place_order`; cleared when reused, order kept |
| Throttle counter | Scope duration | Redis TTL |

No background job is needed. `place_order` looks up a key only among orders created within `IDEMPOTENCY_WINDOW_HOURS`, so an older key is ignored. When an expired key is reused, the service clears it from the old order in the same transaction, so the unique constraint allows the new order. The old order is kept.

```python
# orders/services.py (excerpt)
def _window_start():
    return timezone.now() - timedelta(hours=settings.IDEMPOTENCY_WINDOW_HOURS)


def _replay(customer, key, digest):
    """The order for this key within the window, or None. Raises on a different payload."""
    order = Order.objects.filter(
        customer=customer, idempotency_key=key, created_at__gte=_window_start()
    ).first()
    if order is not None and order.request_hash != digest:
        raise IdempotencyConflict("This Idempotency-Key was used with a different request.")
    return order


def _create(customer, merged, key, digest):
    if key:
        # A key past the window is free to reuse.
        Order.objects.filter(
            customer=customer, idempotency_key=key, created_at__lt=_window_start()
        ).update(idempotency_key=None, request_hash=None)
    ...
```

Blacklisted and expired refresh-token rows stay in the database until simplejwt's `flushexpiredtokens` command is run by hand. They are small and do not affect behaviour.

### 5.3 Account Lockout

Lockout state lives in the database, so it works during a Redis outage and across containers.

- Five failed logins within 15 minutes set `locked_until` to 15 minutes ahead and reset the counter.
- A locked account gets the same generic 401 as a wrong password, so the response does not reveal the lock.
- A successful login after the lock expires resets the counter.

```python
# accounts/lockout.py
from datetime import timedelta

from django.conf import settings
from django.db.models import F
from django.utils import timezone

from accounts.models import User

WINDOW = timedelta(minutes=15)


def record_failure(user_id: int) -> None:
    now = timezone.now()
    # A failure older than the window starts a fresh count.
    User.objects.filter(pk=user_id, failed_login_at__lt=now - WINDOW).update(failed_login_count=0)
    User.objects.filter(pk=user_id).update(
        failed_login_count=F("failed_login_count") + 1, failed_login_at=now
    )
    User.objects.filter(pk=user_id, failed_login_count__gte=settings.LOGIN_LOCK_THRESHOLD).update(
        locked_until=now + timedelta(minutes=settings.LOGIN_LOCK_MINUTES),
        failed_login_count=0,
    )


def is_locked(user) -> bool:
    return user.locked_until is not None and user.locked_until > timezone.now()


def record_success(user_id: int) -> None:
    User.objects.filter(pk=user_id).update(
        failed_login_count=0, failed_login_at=None, locked_until=None
    )
```

The login serializer checks the lock before the password. A failed password calls `record_failure`, and a successful login calls `record_success`. Both locked and wrong-password responses are the same 401.

**Known limit.** Counts are approximate under heavy concurrency. The threshold is a floor, not an exact limit. The per-IP throttle narrows the gap.

## 6. Authorization

Permissions are codes, and roles map to sets of codes. Views declare the codes each action needs. There are two roles, `ADMIN` and `CUSTOMER`.

```python
# accounts/permissions.py
from enum import Enum  # Python 3.10: no StrEnum

from rest_framework.permissions import BasePermission


class Code(str, Enum):
    PRODUCTS_VIEW_ACTIVE = "products.view_active"
    CATALOG_MANAGE = "catalog.manage"
    INVENTORY_VIEW = "inventory.view"
    INVENTORY_ADJUST = "inventory.adjust"
    INVENTORY_VIEW_LEDGER = "inventory.view_ledger"
    DISCOUNTS_MANAGE = "discounts.manage"
    ORDERS_PLACE = "orders.place"
    ORDERS_VIEW_OWN = "orders.view_own"
    ORDERS_VIEW_ALL = "orders.view_all"
    USERS_VIEW_SELF = "users.view_self"
    USERS_MANAGE = "users.manage"
    ADMIN_SITE_ACCESS = "admin_site.access"


ALL_CODES = frozenset(Code)

CUSTOMER_CODES = frozenset(
    {Code.PRODUCTS_VIEW_ACTIVE, Code.ORDERS_PLACE, Code.ORDERS_VIEW_OWN, Code.USERS_VIEW_SELF}
)

# Admins use the admin endpoints; customer-facing codes are left out (plan.md 5).
ADMIN_CODES = ALL_CODES - {Code.PRODUCTS_VIEW_ACTIVE, Code.ORDERS_PLACE, Code.ORDERS_VIEW_OWN}

ROLE_BUNDLES = {
    "ADMIN": ADMIN_CODES,
    "CUSTOMER": CUSTOMER_CODES,
}


def has_codes(user, codes) -> bool:
    if user is None or not user.is_authenticated:
        return False
    return set(codes) <= ROLE_BUNDLES.get(user.role, frozenset())


class HasCodes(BasePermission):
    """The view declares `required_codes`: action name -> codes. Undeclared actions are denied."""

    def has_permission(self, request, view):
        action = getattr(view, "action", None) or request.method.lower()
        required = getattr(view, "required_codes", {}).get(action)
        if required is None:
            return False  # default deny
        return has_codes(request.user, required)
```

**Example view declaration**

```python
class BakeryItemAdminViewSet(ModelViewSet):
    permission_classes = [HasCodes]
    required_codes = {
        "list": [Code.CATALOG_MANAGE],
        "retrieve": [Code.CATALOG_MANAGE],
        "create": [Code.CATALOG_MANAGE],
        "partial_update": [Code.CATALOG_MANAGE],
        "update": [Code.CATALOG_MANAGE],
    }
```

**Ownership checks** are separate from codes. Customer order views filter the queryset by `request.user`, so a guessed ID for another customer's order returns 404.

**Field-level control.** `BakeryItemAdminSerializer` includes cost fields. `ProductPublicSerializer` does not, and the customer product view uses only the public serializer. A test asserts that the public response has no `cost` or `ingredients` keys.

## 7. Catalog and Costing

```python
# catalog/costing.py  (pure, no ORM)
from decimal import Decimal
from common.decimals import quantize_money

def batch_cost(lines, batch_size: Decimal) -> Decimal:
    """lines: iterable of (cost_per_unit, percentage). Returns cost of one batch."""
    total = Decimal("0")
    for cost_per_unit, percentage in lines:
        total += cost_per_unit * (percentage / Decimal("100")) * batch_size
    return total

def cost_price(lines, batch_size: Decimal, units_per_batch: int) -> Decimal:
    return quantize_money(batch_cost(lines, batch_size) / Decimal(units_per_batch))

def margin_percent(selling_price: Decimal, cost: Decimal) -> Decimal:
    if selling_price == 0:
        return Decimal("0")
    return quantize_money((selling_price - cost) / selling_price * Decimal("100"))
```

```python
# catalog/validators.py
RECIPE_TOTAL = Decimal("100.00")

def validate_recipe_percentages(lines):
    """lines: list of (ingredient_id, percentage). Raises ValidationError on any problem."""
    if not lines:
        raise ValidationError("A recipe needs at least one ingredient.")
    seen = set()
    for ingredient_id, pct in lines:
        if pct <= 0 or pct > 100:
            raise ValidationError({"percentage": "Each percentage must be above 0 and at most 100."})
        if ingredient_id in seen:
            raise ValidationError({"ingredient": "Duplicate ingredient in recipe."})
        seen.add(ingredient_id)
    total = sum((pct for _, pct in lines), Decimal("0"))
    if total != RECIPE_TOTAL:
        raise ValidationError({"percentage": f"Percentages must total 100.00 (got {total})."})
```

The same validator runs in the serializer (for the API) and in the model's `clean()` (for Django Admin). Recipe replacement (`PUT .../recipe/`) runs in a transaction, so a failed validation leaves the old recipe intact.

## 8. Discount Engine

The engine is a pure function. It receives the order's lines, the candidate rules, and the date, and returns one discount per line.

```python
# discounts/engine.py  (pure, no ORM)
from dataclasses import dataclass
from decimal import Decimal

@dataclass(frozen=True)
class LineInput:
    index: int                 # position in the request, so results map back
    bakery_item_id: int
    category: str
    unit_price: Decimal
    quantity: int

@dataclass(frozen=True)
class RuleInput:
    id: int
    priority: int
    discount_type: str         # "PERCENT" | "FIXED"
    value: Decimal
    applies_to: str            # "ALL" | "CATEGORY" | "ITEM"
    category: str | None
    bakery_item_id: int | None
    min_quantity: int
    min_order_total: Decimal
    valid_on: bool             # caller computes in BUSINESS_TIMEZONE from valid_from/valid_until/is_active

@dataclass(frozen=True)
class LineDiscount:
    index: int
    rule_id: int | None
    amount: Decimal            # total discount for the line, quantized

def compute_discounts(lines, rules, order_subtotal: Decimal) -> list[LineDiscount]:
    """
    Rules:
    1. Only rules with valid_on=True are considered.
    2. A rule matches a line if its target matches (ALL, same category, or same item),
       and line.quantity >= rule.min_quantity.
    3. A rule with min_order_total applies only if order_subtotal >= min_order_total.
    4. Within a line, the matching rule with the highest priority wins. Ties go to lower id.
    5. PERCENT: amount = line_gross * value / 100.
       FIXED: amount = min(value, unit_price) * quantity.
    6. amount is capped at line_gross. Results are quantized to 2 places, ROUND_HALF_UP.
    """
    ...
```

Order of operations inside `place_order` is important: the subtotal used for `min_order_total` is computed from gross line amounts before any discount.

### 8.1 Business Timezone

Timestamps are stored in UTC. Discount `valid_from` and `valid_until` are calendar dates in `BUSINESS_TIMEZONE`. The caller computes `today` once per request, and `valid_on` is:

```python
from zoneinfo import ZoneInfo
from django.conf import settings
from django.utils import timezone

def business_today():
    return timezone.now().astimezone(ZoneInfo(settings.BUSINESS_TIMEZONE)).date()

def is_valid_on(rule, today) -> bool:
    if not rule.is_active:
        return False
    if rule.valid_from and today < rule.valid_from:
        return False
    if rule.valid_until and today > rule.valid_until:
        return False
    return True
```

The bill shows `created_at` in the business timezone and also includes the UTC ISO string, so the time is unambiguous.

## 9. Order Placement

### 9.1 Algorithm

`orders/services.py: place_order(customer, items, idempotency_key)`

1. **Idempotency pre-check.** If a key is given, load the order with `(customer, key)` and `created_at >= now - IDEMPOTENCY_WINDOW_HOURS`. Keys older than the window are ignored. An expired key is cleared from the old order when the new order is created (see 5.2).
   - If it exists and its `request_hash` matches the hash of this payload, return it with HTTP 200.
   - If it exists with a different hash, raise `IdempotencyConflict` (409).
2. **Input validation.** Merge duplicate `bakery_item` entries by summing quantities. Enforce `ORDER_MAX_LINES` and `ORDER_MAX_QTY_PER_LINE`.
3. **Transaction begins** (`transaction.atomic`).
4. **Lock items.** `BakeryItem.objects.select_for_update().filter(id__in=ids).order_by("id")`. Locking in ID order prevents deadlocks between concurrent orders.
5. **Check availability.** Each item must be active and have `stock_quantity >= quantity`. Collect every failing line, then raise `InsufficientStock` with the list. Nothing is written yet, so a rejected order changes nothing.
6. **Price, cost, and discount.** Unit price comes from `item.selling_price` (server value). Unit cost comes from `catalog.costing.cost_price()` using current ingredient costs, read inside the same transaction. Load active discount rules once, compute `valid_on` with `business_today()`, and call `compute_discounts`.
7. **Create the order.** Insert `Order` and `OrderLine` rows with price, discount, rule name, and cost snapshots. Totals, including `total_cost`, are the sums of the stored line values.
8. **Deduct stock.** For each item, run `UPDATE bakery_item SET stock_quantity = stock_quantity - q WHERE id = ? AND stock_quantity >= q`. Check that exactly one row changed. Then write one `InventoryMovement(reason=ORDER, delta=-q, order=order)` per line.
9. **Commit.** On success, return the order with HTTP 201.
10. **Race on the idempotency key.** If two identical requests run at the same time, the unique constraint raises `IntegrityError` in step 7. Catch it, roll back the inner transaction, reload the existing order, and return it with HTTP 200.

### 9.2 Sequence

```mermaid
sequenceDiagram
    autonumber
    participant C as Customer client
    participant V as OrderCreateView
    participant S as place_order()
    participant DB as PostgreSQL
    participant E as compute_discounts()

    C->>V: POST /orders/ (Idempotency-Key, items)
    V->>V: HasCodes(orders.place), throttle "orders"
    V->>S: place_order(customer, items, key)
    S->>DB: SELECT order WHERE customer, key
    alt key exists and hash matches
        S-->>V: existing order
        V-->>C: 200 original order
    else key exists, hash differs
        S-->>V: IdempotencyConflict
        V-->>C: 409 idempotency_conflict
    else new request
        S->>DB: BEGIN
        S->>DB: SELECT bakery_item FOR UPDATE ORDER BY id
        alt any line lacks stock or is inactive
            S->>DB: ROLLBACK
            S-->>V: InsufficientStock(details)
            V-->>C: 409 insufficient_stock
        else all lines available
            S->>E: lines, active rules, subtotal
            E-->>S: per-line discounts
            S->>DB: INSERT order, order_lines (snapshots)
            S->>DB: UPDATE stock WHERE stock >= q (per line)
            S->>DB: INSERT inventory_movement (per line)
            S->>DB: COMMIT
            S-->>V: order
            V-->>C: 201 order + bill
        end
    end
```

### 9.3 Failure behaviour

| Failure | Result | State change |
|---|---|---|
| Unknown or inactive item | 400 `validation_error` | None |
| Quantity out of range | 400 `validation_error` | None |
| Insufficient stock on any line | 409 `insufficient_stock` with the failing lines | None |
| Same key, same payload | 200 original order | None |
| Same key, different payload | 409 `idempotency_conflict` | None |
| Database error during step 7 or 8 | 500 `server_error` | Rolled back |
| Throttle exceeded | 429 with `Retry-After` | None |
| Account locked | 401, same generic response as a wrong password | None |

## 10. Inventory Service

`inventory/services.py` is the only module that changes `stock_quantity`.

```python
def adjust_stock(*, target, delta: int | Decimal, reason: str, actor=None, order=None):
    """Atomically change stock for a BakeryItem or Ingredient and write the ledger row."""
    if delta == 0:
        raise ValidationError("Delta must be non-zero.")
    with transaction.atomic():
        obj = type(target).objects.select_for_update().get(pk=target.pk)
        new_value = obj.stock_quantity + delta
        if new_value < 0:
            raise InsufficientStock(...)
        obj.stock_quantity = new_value
        obj.save(update_fields=["stock_quantity"])
        InventoryMovement.objects.create(
            target_type=..., bakery_item=..., ingredient=..., delta=delta,
            reason=reason, order=order, actor=actor,
        )
        return obj
```

- `RESTOCK` and `ADJUSTMENT` come from admin endpoints. `ORDER` comes from `place_order`. `CANCEL_REVERSAL` is reserved for a future cancel feature.
- The check `new_value < 0` happens after the row lock, so concurrent adjustments cannot overshoot.

## 11. Bills

`orders/bills.py: build_bill(order)` reads only stored snapshots. It never recalculates prices or discounts, so an old bill always matches what the customer was charged.

```json
{
  "order_id": 12,
  "status": "PLACED",
  "created_at": "2026-12-05T10:00:00Z",
  "lines": [
    {"index": 0, "item": "Chocolate Cupcake", "quantity": 6,
     "unit_price": "45.00", "gross": "270.00",
     "discount": "9.00", "rule": "Cupcake 10% off", "line_total": "261.00"}
  ],
  "subtotal": "270.00",
  "discount_total": "9.00",
  "grand_total": "261.00"
}
```

Rule names are stored as a snapshot on `OrderLine` (`rule_name`), so a renamed or deleted rule does not change old bills. The bill serializer is used for both the placement response and `GET /orders/{id}/bill/`.

**Cost visibility.** Cost fields exist only on admin serializers. The customer bill and customer order serializers do not include `unit_cost`, `line_cost`, or `total_cost`. `GET /admin/orders/` includes them, plus margin per line.

## 12. API Layer

**Response shapes**

```json
// success (single)
{"id": 12, "status": "PLACED", "...": "..."}

// success (list, paginated)
{"count": 45, "next": "http://.../api/v1/orders/?page=2", "previous": null,
 "results": [{"id": 12}, {"id": 11}]}

// error
{"error": {"code": "insufficient_stock",
           "message": "Not enough stock for 2 item(s).",
           "details": {"lines": [{"bakery_item": 3, "requested": 5, "available": 2}]}}}
```

**Error codes**

| Code | HTTP | Raised when |
|---|---|---|
| `validation_error` | 400 | Serializer or service input invalid |
| `unauthenticated` | 401 | Missing or invalid token |
| `permission_denied` | 403 | Token valid, codes missing |
| `not_found` | 404 | Unknown resource, or not owned by the caller |
| `insufficient_stock` | 409 | Any line lacks stock |
| `idempotency_conflict` | 409 | Key reused with a different payload |
| `throttled` | 429 | Rate limit hit |
| `server_error` | 500 | Unhandled exception (generic message, logged with traceback) |

```python
# common/exceptions.py (sketch)
def api_exception_handler(exc, context):
    if isinstance(exc, DomainError):          # InsufficientStock, IdempotencyConflict, ...
        return Response({"error": exc.as_dict()}, status=exc.status_code)
    response = drf_exception_handler(exc, context)
    if response is None:
        logger.exception("Unhandled error")
        return Response({"error": {"code": "server_error",
                                   "message": "An unexpected error occurred."}},
                        status=500)
    return Response({"error": normalise(response.data)}, status=response.status_code)
```

**Pagination.** `StandardPagination` uses `page_size = 20` and `max_page_size = 100`, with a `page_size` query parameter.

**Throttling.** Scopes are `ip` (every request), `user`, `login`, `register`, and `orders` (`POST /orders/`). See 5.1.

## 13. Admin Panel (Django Admin)

| Model | Admin class behaviour |
|---|---|
| `Ingredient` | Editable list, search by name, filter by `is_active` |
| `BakeryItem` | Inline `RecipeLine` formset, validated with the same validator; read-only `stock_quantity` (changes go through the stock action) |
| `RecipeLine` | Used only as an inline |
| `DiscountRule` | Editable; list shows active window and priority |
| `InventoryMovement` | Read-only; no add, change, or delete |
| `Order`, `OrderLine` | Read-only; no add or delete |
| `User` | Role editable by superusers only; role field hidden for other staff |

**Access.** `has_permission` on each admin class requires `is_staff` and `has_codes(user, [Code.ADMIN_SITE_ACCESS])`. Customers who log in get the Django Admin "no permission" page.

**Stock from Django Admin.** A custom admin action "Restock" calls `adjust_stock(reason=RESTOCK)`, so manual changes still write to the ledger.

## 14. Concurrency Summary

| Operation | Mechanism | Why |
|---|---|---|
| Order placement | `SELECT ... FOR UPDATE` on items, ordered by id | Stock cannot go negative under load |
| Stock deduction | Conditional `UPDATE ... WHERE stock >= q` and row-count check | Second guard against overselling |
| Admin stock adjustment | `select_for_update` in `adjust_stock` | Ledger and counter stay in step |
| Idempotent replay | Unique constraint on (customer, key) | Two identical requests cannot both create orders |
| Recipe replacement | Transaction around delete and insert | No half-replaced recipe |

Locks are held only for the stock check, the counter update, and the ledger insert. Discount calculation and serialization happen inside the transaction but do not touch other rows.

## 15. Testing Design

| Layer | Tool | What it covers |
|---|---|---|
| Pure functions | `unittest` on `engine.py`, `costing.py`, `validators.py` | Rules, rounding, edge cases, no database |
| Services | Django `TestCase` | Order placement, stock adjustment, ledger invariant |
| API | DRF `APITestCase` | Auth flow, permission matrix, ownership, error shape, throttling |
| Matrix | Parametrised test over routes × roles | Every route has codes; expected status for anonymous, customer, admin |
| Concurrency (PostgreSQL only) | `TransactionTestCase` with threads | Last-unit race and same-key race; skipped on SQLite, run with the Docker test command |

**Security, expiry, and time tests**
- Registration: a duplicate email in any case is 400 and creates no account; a new customer can use customer endpoints at once; `PATCH /auth/me/` cannot change role or email.
- Client IP: a spoofed `X-Forwarded-For` counts against the real peer (`REMOTE_ADDR`).
- Per-IP: the `ip` limit counts one address across different accounts and invalid-token requests. `login` and `register` limits apply per address.
- Redis failure: login stays throttled by the local limiter, lockout still applies, and order placement continues (manual check in Compose).
- Lockout: five failures from different IPs lock the account, the lock expires after the set period, and the response stays a generic 401 while locked.
- Expiry: an idempotency key past the window can be reused; the new request creates a new order and the old order is kept.
- Business timezone: time-travel tests (`time-machine` or equivalent) at 23:30 and 00:30 Asia/Kolkata around a rule's `valid_until`.
- Cost snapshots: unchanged after an ingredient price update; customer bill has no cost keys.

**Route declaration test.** Iterate over all registered URL patterns and assert that each view's `required_codes` covers every action it exposes. A new endpoint without a declaration fails the build.

**Query-count tests.** `assertNumQueries` on the bill and order-list endpoints, so an N+1 regression fails.

## 16. Deployment

```mermaid
flowchart LR
    subgraph Compose["docker compose"]
        W["web<br/>gunicorn, non-root,<br/>HEALTHCHECK /healthz/"]
        D[("db<br/>postgres:16<br/>volume: pgdata")]
        M["migrate<br/>one-off: manage.py migrate"]
        R[("redis<br/>cache and throttles<br/>no host port")]
    end
    W --> D
    M --> D
    W --> R
    Host["Host :8000"] --> W
```

- Compose has three services: `web`, `db` (Postgres 16), and `redis`.
- `docker compose up -d --build` starts `db` and `redis`, then `web` once both are healthy. The `web` entrypoint (`scripts/entrypoint.sh`) waits for the database and runs `migrate` (`RUN_MIGRATIONS=1`).
- Production: `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build` (prod settings for `web`, no test tools).
- Redis has a password, and its port is not published to the host.
- `web` waits for `db` to report healthy.
- Secrets come from an `.env` file that is git-ignored. `.env.example` lists every variable.
- Tests run with `docker compose run --rm web python manage.py test --settings=config.settings.test` (needs `INSTALL_DEV=true`). They run against Postgres, so the two concurrency tests run too.
- Image: multi-stage build, pinned Python and dependency versions, non-root user, no `.env` or `.idea` copied in (see `.dockerignore`).

## 17. Observability (minimum)

- **Logs:** one line per request with method, path, status, duration, and user ID. No tokens, passwords, or request bodies.
- **Errors:** unhandled exceptions are logged with traceback and returned as `server_error`.
- **Health:** `/healthz/` checks the database only. A Redis outage must not remove app containers from the load balancer. Redis status is exported as a metric and alerted on, not used for routing.
- **Audit:** the ledger for stock; `django-simple-history` for prices and recipes.
- **Security events:** throttle backend failures are logged at error level with the scope. Bearer tokens, JWTs, and password or token values are redacted from all log lines.

## 18. Implementation Order

This follows the milestones in `plan.md` section 10.

1. Bootstrap: settings split, DRF, error handler, pagination, health check.
2. Accounts: custom user, register, JWT, permission codes, `HasCodes`, route declaration test.
3. Catalog: models, validator, costing, admin serializers, recipe replacement.
4. Inventory: ledger model, `adjust_stock`, summary and ledger endpoints.
5. Discounts: model, pure engine with unit tests, admin CRUD.
6. Orders: `place_order`, idempotency, bills, ownership-scoped history, indexes.
7. Django Admin: inlines, read-only views, restock action, role-aware user admin.
8. Hardening: throttles, query-count tests, matrix tests, concurrency test.
9. Docker: Dockerfile, compose, entrypoint.
10. Docs: README, Postman collection, `ai-artifacts/`, final `plan.md`.

## 19. Open Items

These are carried from `plan.md` section 13 and are not decided here:

1. Whether orders must also deduct ingredient stock.
2. Currency and tax handling.
3. Whether customers can cancel orders in phase 1.
4. Whether `main.py` and the PyCharm template are removed.
5. Exact throttle and cap values, which are configurable.
6. Whether `BUSINESS_TIMEZONE` should be `Asia/Kolkata` for all discount dates.
7. Lockout threshold and duration (5 failures in 15 minutes, 15-minute lock), and whether admin accounts need stricter values.
8. Per-IP rates (`ip` 300/min, `login` 5/min). Confirm both, including whether offices or carrier NAT need a higher `login` limit.

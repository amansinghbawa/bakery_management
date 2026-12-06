# Bakery Management API

Backend for a bakery: admins manage ingredients, recipes, stock, and discount rules; customers browse products, place orders, and get bills. Django 5.2, Django REST Framework, JWT, PostgreSQL, Redis. No frontend.

| Document | What it holds |
|---|---|
| [`requirement.md`](requirement.md) | The assignment, reduced to what shapes the build |
| [`plan.md`](plan.md) | Decisions, security, milestones, and requirement traceability |
| [`plan/design.md`](plan/design.md) | Data model, auth, permissions, costing, discounts, order placement, deployment |
| [`plan/concepts.md`](plan/concepts.md) | Every concept used, in plain words |
| [`plan/tasks/`](plan/tasks/) | Task breakdown, test case tables, and notes per task |
| [`ai-artifacts/`](ai-artifacts/) | How AI was used: collaboration overview, decision log, prompt log, design notes, demo script |

## Branches and pull requests

One branch per task, stacked in dependency order: each branch starts from the previous one. Each pull request targets the previous branch, so its diff holds **only that task's changes**. Review them in this order:

| Order | PR | Branch | Base | Task | What to review |
|---|---|---|---|---|---|
| 1 | [#1](https://github.com/amansinghbawa/bakery_management/pull/1) | `chore/bootstrap` | `main` | [01](plan/tasks/01-project-setup.md) | Planning documents (`plan.md`, `plan/`), Django project, settings split, error shape, pagination, `/healthz/` |
| 2 | [#6](https://github.com/amansinghbawa/bakery_management/pull/6) | `feature/accounts` | `chore/bootstrap` | [02](plan/tasks/02-user-auth.md) | Custom user, registration, email verification, JWT, lockout, Redis throttles, per-IP middleware, allowlist |
| 3 | [#7](https://github.com/amansinghbawa/bakery_management/pull/7) | `feature/catalog` | `feature/accounts` | [03](plan/tasks/03-catalog.md) | Ingredients, bakery items, recipes at 100%, costing, admin and product endpoints, `seed_demo` |
| 4 | [#2](https://github.com/amansinghbawa/bakery_management/pull/2) | `feature/inventory` | `feature/catalog` | [04](plan/tasks/04-inventory.md) | Append-only stock ledger, the single stock-writing service, stock endpoints |
| 5 | [#3](https://github.com/amansinghbawa/bakery_management/pull/3) | `feature/orders` | `feature/inventory` | [05](plan/tasks/05-orders-and-discounts.md) | Discount rules and engine, order placement with locking and idempotency, bills, history |
| 6 | [#5](https://github.com/amansinghbawa/bakery_management/pull/5) | `feature/django-admin` | `feature/orders` | [06](plan/tasks/06-admin-customisation.md) | Admin site access rule, user admin, admin login lockout, catalog, inventory, and order admins |
| 7 | [#4](https://github.com/amansinghbawa/bakery_management/pull/4) | `test/suite-hardening` | `feature/django-admin` | [07](plan/tasks/07-hardening-and-scalability.md) | Route declaration check, permission matrix, log redaction, bandit, pip-audit, CI |
| 8 | [#8](https://github.com/amansinghbawa/bakery_management/pull/8) | `chore/docker` | `test/suite-hardening` | [08](plan/tasks/08-docker-and-deployment.md) | Dockerfile, entrypoint, cron, Compose with Postgres, Redis, and Mailpit |
| 9 | [#9](https://github.com/amansinghbawa/bakery_management/pull/9) | `docs/readme-postman` | `chore/docker` | [09](plan/tasks/09-documentation-and-submission.md) | README, final Postman collection, `ai-artifacts/` |

`docs/readme-postman` holds the whole project. A local `dev` branch merges the stack for integration. The task files in [`plan/tasks/`](plan/tasks/) list each task's subtasks, test cases, and notes.

## Quick start (Docker)

Needs Docker with Compose v2.

```bash
cp .env.example .env
# Edit .env: set DJANGO_SECRET_KEY, POSTGRES_PASSWORD, REDIS_PASSWORD
# (letters, digits, - and _ only; generate with: python3 -c "import secrets; print(secrets.token_urlsafe(32))")
docker compose --profile dev up -d --build
docker compose ps                                   # web becomes "healthy" within about a minute
curl http://localhost:8000/healthz/                 # {"status": "ok"}
docker compose exec web python manage.py seed_demo  # demo users, ingredients, items, one discount rule
```

- API: `http://localhost:8000/api/v1/`
- Django Admin: `http://localhost:8000/admin/` (log in as `demo_admin`)
- Mailpit (verification emails): `http://localhost:8025`
- Tests in the container, on PostgreSQL: `docker compose run --rm web python manage.py test --settings=config.settings.test`
- Production stack (prod settings, no test tools, no Mailpit, admin at `/staff-console/`): `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build`

Services: `web` (gunicorn, non-root), `db` (Postgres 16), `redis` (password, no host port), `cron` (daily cleanup at 03:00 IST), `mailpit` (dev profile only). Postgres and Redis publish no ports.

## Local setup (no Docker)

Needs Python 3.10. Uses SQLite. Redis is optional: without it, throttles fall back to a per-process limiter and log an error per request.

```bash
python3.10 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
export EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend   # print emails in the terminal
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

No `.env` is needed locally: development defaults apply (`config.settings.dev`). If you do copy `.env.example`, keep comments on their own lines; django-environ reads an inline `# comment` as part of the value.

## Demo accounts

`seed_demo` creates (development only; it refuses to run with `DEBUG` off):

| User | Role | Password |
|---|---|---|
| `demo_admin` | ADMIN, staff, superuser | `demo-pass-12345` |
| `demo_customer` | CUSTOMER, email verified | `demo-pass-12345` |

Plus five ingredients, three items with stock (Chocolate Cupcake, Butter Croissant, Plain Bread), and the rule "Cupcake 10% off (6 or more)".

## API

Base path `/api/v1/`. Send `Authorization: Bearer <access>`. Errors always look like `{"error": {"code", "message", "details"}}`. Lists are paginated (`count`, `next`, `previous`, `results`; 20 per page, `page_size` up to 100).

| Area | Endpoints | Who |
|---|---|---|
| Auth | `POST auth/register/`, `GET auth/verify-email/?token=`, `POST auth/verify-email/resend/`, `POST auth/token/`, `POST auth/token/refresh/`, `POST auth/token/blacklist/`, `GET PATCH auth/me/` | Anyone / signed in |
| Products | `GET products/` (`?category=`, `?search=`), `GET products/{id}/` | Verified customer, `SERVICE` |
| Orders | `POST orders/` (`Idempotency-Key` header), `GET orders/`, `GET orders/{id}/`, `GET orders/{id}/bill/` | Verified customer, own orders only |
| Catalog | `admin/ingredients/`, `admin/bakery-items/` (GET, POST, PATCH), `PUT admin/bakery-items/{id}/recipe/`, `POST .../{id}/deactivate/`, `DELETE admin/bakery-items/{id}/` | Admin |
| Inventory | `POST admin/bakery-items/{id}/stock/`, `POST admin/ingredients/{id}/stock/`, `GET admin/inventory/`, `GET admin/inventory/movements/` | Admin (`SERVICE` can read the summary) |
| Discounts | `admin/discount-rules/` (GET, POST, PATCH, DELETE) | Admin |
| Orders (admin) | `GET admin/orders/` (`?customer=`, `?date_from=`, `?date_to=`), `GET admin/orders/{id}/` | Admin |
| Health | `GET /healthz/` | Anyone |

### Examples

```bash
API=http://localhost:8000/api/v1

# Customer: register (verify through the emailed link), then log in
curl -s -X POST $API/auth/register/ -H 'Content-Type: application/json' \
  -d '{"username": "ana", "email": "ana@example.com", "password": "a-long-enough-pass-1"}'

TOKEN=$(curl -s -X POST $API/auth/token/ -H 'Content-Type: application/json' \
  -d '{"username": "demo_customer", "password": "demo-pass-12345"}' | python3 -c 'import sys, json; print(json.load(sys.stdin)["access"])')

# Customer: products, then an order (6 cupcakes get the 10% rule)
curl -s $API/products/ -H "Authorization: Bearer $TOKEN"
curl -s -X POST $API/orders/ -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: order-001' -d '{"items": [{"bakery_item": 1, "quantity": 6}]}'
curl -s $API/orders/ -H "Authorization: Bearer $TOKEN"

ADMIN=$(curl -s -X POST $API/auth/token/ -H 'Content-Type: application/json' \
  -d '{"username": "demo_admin", "password": "demo-pass-12345"}' | python3 -c 'import sys, json; print(json.load(sys.stdin)["access"])')

# Admin: create an ingredient and an item with a recipe totalling 100.00
curl -s -X POST $API/admin/ingredients/ -H "Authorization: Bearer $ADMIN" -H 'Content-Type: application/json' \
  -d '{"name": "Milk", "unit": "ml", "cost_per_unit": "0.0600"}'
curl -s -X POST $API/admin/bakery-items/ -H "Authorization: Bearer $ADMIN" -H 'Content-Type: application/json' \
  -d '{"name": "Milk Bun", "category": "bread", "batch_size": "1000", "units_per_batch": 20, "selling_price": "25.00",
       "recipe": [{"ingredient": 1, "percentage": "70.00"}, {"ingredient": 2, "percentage": "30.00"}]}'

# Admin: restock, then read the stock summary and ledger
curl -s -X POST $API/admin/bakery-items/1/stock/ -H "Authorization: Bearer $ADMIN" -H 'Content-Type: application/json' \
  -d '{"delta": "12", "reason": "RESTOCK"}'
curl -s $API/admin/inventory/ -H "Authorization: Bearer $ADMIN"
curl -s "$API/admin/inventory/movements/?bakery_item=1" -H "Authorization: Bearer $ADMIN"
```

Bill example (the order above):

```json
{"order_id": 1, "customer": "demo_customer", "status": "PLACED",
 "created_at": "2026-12-05T10:00:00Z", "created_at_local": "2026-12-05T15:30:00+05:30",
 "lines": [{"index": 0, "bakery_item": 1, "item": "Chocolate Cupcake", "quantity": 6,
            "unit_price": "45.00", "gross": "270.00", "discount": "27.00",
            "rule": "Cupcake 10% off (6 or more)", "line_total": "243.00"}],
 "subtotal": "270.00", "discount_total": "27.00", "grand_total": "243.00"}
```

Key behaviour: prices come from the server only; the whole order is rejected if any line lacks stock (409 `insufficient_stock`); a replayed `Idempotency-Key` returns the original order (200) and a different payload with the same key is 409; customers never see cost fields; admins see cost and margin per line.

## Postman

Import `postman/bakery.postman_collection.json` and `postman/bakery.local.postman_environment.json`. Run `seed_demo` first, then run the whole collection in order. The collection logs in four times, and login is limited to 5 per minute per IP: wait a minute before rerunning it, or after trying the curl examples above, or you will see 429 responses. Login requests store tokens; every request checks its status and error code. "Verify email" is skipped unless you paste the token from Mailpit into `verifyToken`.

From the command line:

```bash
npx newman run postman/bakery.postman_collection.json -e postman/bakery.local.postman_environment.json
```

## Tests and checks

```bash
python manage.py test --settings=config.settings.test             # all tests (SQLite skips 2 PostgreSQL-only tests)
coverage run manage.py test --settings=config.settings.test && coverage report
ruff check .
python manage.py makemigrations --check --dry-run
bandit -c pyproject.toml -r .
pip-audit -r requirements.txt
scripts/test_report.sh <name>                                      # all of the above into test-results/<name>.log (git-ignored)
```

CI (`.github/workflows/ci.yml`) runs the same commands on PostgreSQL, so the two concurrency tests run there.

## Configuration

Every variable is listed in [`.env.example`](.env.example) and in `plan/design.md` section 4. Production settings refuse to start without `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, and `DATABASE_URL`.

## Project layout

```
accounts/    users, JWT login, email verification, lockout, permission codes, admin site
catalog/     ingredients, bakery items, recipes, costing, products, seed_demo
inventory/   stock ledger and the only service that writes stock
discounts/   discount rules and the pure discount engine
orders/      order placement, bills, history, idempotency key cleanup
common/      error shape, pagination, throttles, per-IP middleware, allowlist, log redaction, route check
config/      settings (base, dev, test, prod) and URLs
scripts/     container entrypoint, cron loop, test report
plan/        design, concepts glossary, and task breakdowns (plan.md stays at the root)
ai-artifacts/  how AI was used and how its output was checked
postman/     Postman collection and local environment
```

## How AI was used

The project was built with Claude as a pair programmer: planning from the assignment document, design, task breakdown, implementation task by task, tests, and live checks. Every change was run against the test suite and, for each task, against a live server with the Postman collection. See [`ai-artifacts/`](ai-artifacts/) for how the work was split between the developer and the AI ([`ai-collaboration.md`](ai-artifacts/ai-collaboration.md)), every design decision with its options and reason ([`decision-log.md`](ai-artifacts/decision-log.md)), the prompt log, design notes, the plan review, the issues the developer's checks caught in AI output, and the demo script.

# Demo Script (follow-up session, about 20 minutes)

## 1. Architecture (4 min)

- `README.md` table of documents: requirement → plan → design → tasks → code → tests.
- Apps: `accounts`, `catalog`, `inventory`, `discounts`, `orders`, `common`. One rule per app worth naming:
  - `catalog`: cost is derived (`catalog/costing.py`), never stored.
  - `inventory`: only `inventory/services.py` writes stock; every change is a ledger row.
  - `discounts`: the engine is a pure function (`discounts/engine.py`).
  - `orders`: bills read snapshots, never recalculate.
  - `accounts`: permission codes with default deny.
- Branch chain in `plan.md` section 10.

## 2. Live run (5 min)

```bash
docker compose --profile dev up -d --build && docker compose ps
docker compose exec web python manage.py seed_demo
docker compose run --rm web python manage.py test --settings=config.settings.test
npx newman run postman/bakery.postman_collection.json -e postman/bakery.local.postman_environment.json
```

Show in Postman: an order of 6 cupcakes (10% rule), the replay with the same `Idempotency-Key` (200, same order), the conflict (409), and the admin order list with cost and margin. Open Mailpit to show a verification email, and the Django Admin order page (read-only, margin per line).

## 3. How the developer's checks caught an AI mistake (4 min)

Use `ai-artifacts/reviews/bugs-caught.md`, item 6 (history order) or item 2 (admin self-lockout).

- Item 6: the AI wrote `Order.objects.filter(...).annotate(item_count=Count("lines"))` and relied on `Meta.ordering`. Django ignores `Meta.ordering` on `GROUP BY` queries. T5-28 (25 orders, newest first) failed. Fix: explicit `order_by`.
- Item 2: caught by the live run the developer required for every task. Shows why unit tests alone are not the done condition.

## 4. Stock locking walkthrough (5 min)

`orders/services.py: _create()`:

1. `select_for_update().filter(pk__in=merged).order_by("pk")`: lock rows in id order, so concurrent orders cannot deadlock.
2. Check every line before writing; collect all short lines into one 409.
3. Price from `selling_price`, discounts from the engine, `unit_cost` snapshot.
4. `deduct_stock()` → `adjust_stock()`: re-reads the locked row, refuses below zero, writes counter and ledger together.

Tests: T5-14 (one short line rejects everything), T5-13 (ledger rows with order reference), T4-06 and T5-23 (concurrency, PostgreSQL, run in CI and Docker).

## 5. How decisions were made (2 min, if asked)

- `ai-artifacts/ai-collaboration.md` section 4: accepted, refined, and deferred AI proposals.
- Pick one decision and walk it: D10 (hybrid login protection, from the developer's question about Redis failure) or D19 (ADMIN bundle, held to the plan by a test written from the plan).
- `ai-artifacts/reviews/plan-review.md`: nine gaps closed before any code, and the runtime checks added beyond it.

## 6. Questions to be ready for

- Why a ledger plus a counter? Fast reads from the counter, audit and invariant check from the ledger.
- What happens when Redis is down? `design-notes/hybrid-login-protection.md`.
- Why deduct finished items, not ingredients? `design-notes/inventory-semantics.md`.
- Why does one discount win instead of stacking? `design-notes/discounts-and-money.md`.
- Why can admins not place orders? `design-notes/permissions.md`.
- What is not built? Best-seller report, price and recipe audit history (`plan.md` section 12).

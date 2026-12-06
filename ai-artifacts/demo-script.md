# Demo Script (follow-up session, about 20 minutes)

## 1. Architecture (4 min)

- `README.md` table of documents: requirement → plan → design → tasks → code → tests.
- Apps: `accounts`, `catalog`, `inventory`, `discounts`, `orders`, `common`. One rule per app worth naming:
  - `catalog`: cost is derived (`catalog/costing.py`), never stored.
  - `inventory`: only `inventory/services.py` writes stock; every change locks the row and refuses a result below zero.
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

Show in Postman: an order of 6 cupcakes (10% rule), the replay with the same `Idempotency-Key` (200, same order), the conflict (409), and the admin order list with cost and margin. Open the Django Admin order page (read-only, margin per line).

## 3. How the developer's checks caught an AI mistake (4 min)

Use `ai-artifacts/reviews/bugs-caught.md`, item 4 (history order) or item 10 (container permissions).

- Item 4: the AI wrote `Order.objects.filter(...).annotate(item_count=Count("lines"))` and relied on `Meta.ordering`. Django ignores `Meta.ordering` on `GROUP BY` queries. T5-28 (25 orders, newest first) failed. Fix: explicit `order_by`.
- Item 10: caught by the developer's own `docker compose up`, the live run required for every task. Shows why unit tests alone are not the done condition.

## 4. Stock locking walkthrough (5 min)

`orders/services.py: _create()`:

1. `select_for_update().filter(pk__in=merged).order_by("pk")`: lock rows in id order, so concurrent orders cannot deadlock.
2. Check every line before writing; collect all short lines into one 409.
3. Price from `selling_price`, discounts from the engine, `unit_cost` snapshot.
4. `deduct_stock()` → `adjust_stock()`: re-reads the locked row, refuses below zero, updates the counter in the same transaction.

Tests: T5-14 (one short line rejects everything), T5-13 (stock deducted for every line), T4-06 and T5-23 (concurrency, PostgreSQL, run with the Docker test command).

## 5. How decisions were made (2 min, if asked)

- `ai-artifacts/ai-collaboration.md` section 4: accepted, refined, and deferred AI proposals.
- Pick one decision and walk it: D06 (one locked stock service instead of each caller writing stock) or D13 (ADMIN bundle, held to the plan by a test written from the plan).
- `ai-artifacts/reviews/plan-review.md`: seven gaps closed before any code, and the runtime checks added beyond it.

## 6. Questions to be ready for

- Why deduct finished items, not ingredients? `design-notes/inventory-semantics.md`.
- Why does one discount win instead of stacking? `design-notes/discounts-and-money.md`.
- Why can admins not place orders? `design-notes/permissions.md`.
- What is not built? The best-seller report (discount rules were chosen as the extra feature) and the scaling items in `plan.md` section 12.

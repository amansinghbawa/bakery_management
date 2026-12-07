# 05. Orders and Discounts

**Goal:** the discount engine, order placement with locking and idempotency, cost and price snapshots, bills, customer order history, and admin order views.

**Depends on:** 03, 04
**Branch:** `feature/orders` (discounts are the first commits on this branch; no separate `feature/discounts` branch)

## Subtasks

### Discounts

- [x] 5.1 `DiscountRule` model: name, active flag, type (`PERCENT`, `FIXED`), value, target (`ALL`, `CATEGORY`, `ITEM`), `min_quantity`, `min_order_total`, `valid_from`, `valid_until`, `priority`.
- [x] 5.2 `discounts/engine.py: compute_discounts()` (pure). Rules as in `design.md` section 8.
- [x] 5.3 `business_today()` and `is_valid_on()` in `BUSINESS_TIMEZONE`.
- [x] 5.4 Admin CRUD for rules: `/admin/discount-rules/` (`discounts.manage`).

### Orders

- [x] 5.5 `Order` model: customer, status, idempotency key with `request_hash`, subtotal, discount total, grand total, total cost. `OrderLine` model: item (PROTECT), quantity 1 to 100, unit price, line discount, rule name, unit cost, line cost, line total.
- [x] 5.6 Indexes from `design.md` section 3.
- [x] 5.7 `orders/services.py: place_order()`: idempotency pre-check within the window, merge duplicate lines, lock items ordered by id, check availability, price from the server, apply discounts, snapshot cost, create order, deduct stock through task 04's service.
- [x] 5.8 Race handling: catch the unique-key `IntegrityError`, reload the existing order, return 200.
- [x] 5.9 `POST /orders/` (`Idempotency-Key` header, 201 or 200 on replay).
- [x] 5.10 `GET /orders/` (paginated, newest first), `GET /orders/{id}/`, `GET /orders/{id}/bill/`. Owner only; other customers get 404.
- [x] 5.11 `orders/bills.py: build_bill()` from snapshots only. No cost fields in the customer serializers.
- [x] 5.12 `GET /admin/orders/` with cost and margin per line (`orders.view_all`).

## Acceptance

- Two products at two quantities with one rule produce a correct bill.
- A multi-line order with one short line is rejected, and nothing changes.
- A replayed key returns the original order without deducting stock again.
- Customers see only their own orders, and no cost fields appear anywhere in customer responses.

## Test cases

### Discount engine (unit)

| ID | Layer | Case | Expected |
|---|---|---|---|
| T5-01 | unit | 10% on 6 × 45.00 | Discount `27.00` |
| T5-02 | unit | Fixed 5.00 per unit on an item priced 3.00 | Capped at `3.00` per unit |
| T5-03 | unit | Rule with `min_quantity = 5`, line quantity 4 | No discount |
| T5-04 | unit | Rule with `min_order_total = 500`, subtotal 499 and then 500 | No discount, then discount |
| T5-05 | unit | Category-targeted rule | Applies to matching category only |
| T5-06 | unit | Item-targeted rule | Applies to that item only |
| T5-07 | unit | Two matching rules, different priority; then equal priority | Higher priority wins; tie goes to lower id |
| T5-08 | unit | Rule with `valid_until` yesterday; rule with `valid_until` today | First ignored; second applies |
| T5-09 | unit | Inactive rule | Ignored |
| T5-10 | unit | Property test (hypothesis): any inputs | Discount never exceeds line gross; never negative |
| T5-11 | unit | Rounding boundary `33.335` at two places | `33.34` (ROUND_HALF_UP) |

### Orders (service and API)

| ID | Layer | Case | Expected |
|---|---|---|---|
| T5-12 | service | Two products, quantities 3 and 6, one rule | Subtotal, discount total, and grand total match hand calculation |
| T5-13 | service | Successful order | Stock deducted exactly by quantity for every line |
| T5-14 | service | Three lines, the last one short | 409 `insufficient_stock` with details; no order row; every item's stock unchanged |
| T5-15 | service | Inactive item in the order | 400; no change |
| T5-16 | api | Quantity 0, -1, and 101 | 400 each |
| T5-17 | api | 51 lines | 400 |
| T5-18 | service | Same item twice in one request | Lines merged; availability checked on the total |
| T5-19 | api | Body includes `unit_price` | Ignored; bill uses server price |
| T5-20 | api | Same key and same payload twice | Second returns 200 with the same order id; stock deducted once |
| T5-21 | api | Same key, different payload | 409 `idempotency_conflict` |
| T5-22 | service | Key older than 24 hours (time-machine) reused | New order created; old order kept |
| T5-23 | service | Two identical requests in parallel threads (PostgreSQL only) | One order created |
| T5-24 | service | Ingredient cost changes after the order | Order `unit_cost` unchanged |
| T5-25 | api | Customer order response and bill | No `cost`, `unit_cost`, `line_cost`, or `total_cost` keys |
| T5-26 | api | Admin `GET /admin/orders/` | `line_cost`, line margin, and order margin present |
| T5-27 | api | Customer B requests customer A's order and bill | 404 for both |
| T5-28 | api | Customer history with 25 orders | Paginated; newest first; only own orders |
| T5-31 | api | Admin places an order | 403 |
| T5-32 | service | Rule ending today (IST): order at 23:30 IST, then at 00:30 IST next day | Applies, then does not apply |
| T5-33 | api | Bill timestamps | UTC ISO string and business-time value both present |
| T5-34 | service | Delete a bakery item with orders | Blocked by PROTECT; item can be deactivated |
| T5-35 | api | Rule renamed after the order | Old bill shows the snapshot name |
| T5-36 | api | Customer `POST /admin/discount-rules/` | 403 |
| T5-37 | service | Margin of a discounted line and of its order | Computed on the total after discount: 50.62% for the line (not 55.56% on list price), 57.45% for the order |
| T5-38 | service | Margin of a line made free by a discount | Empty (`null`), not 0% |
| T5-39 | concurrency | Two requests with the same key while the item is locked, stock for one order only (PostgreSQL) | One order created, the other request replays it; no `insufficient_stock` |

## Notes

- Tests T5-01 to T5-39 are in `discounts/tests/` and `orders/tests/`. T5-23 and T5-39 (parallel requests) run only on PostgreSQL; they are skipped on SQLite and run in Docker.
- Stock is deducted through `inventory.services.deduct_stock` after the items are locked in id order, so `stock_quantity` is still written only by the inventory service.
- A key older than `IDEMPOTENCY_WINDOW_HOURS` (24) is ignored by the pre-check and cleared inside the transaction when it is reused, so no background job is needed.
- Admins hold every code except `orders.place` (T5-31): they manage the shop but do not buy. `design.md` section 6 is updated.
- Unknown or inactive items return 400 `validation_error`. Short stock returns 409 `insufficient_stock` with every failing line.
- `OrderLine` also snapshots `item_name`, so renaming an item does not change old bills.
- Found while testing: Django ignores `Meta.ordering` on `GROUP BY` queries, so the history view orders explicitly (newest first).
- `seed_demo` adds "Cupcake 10% off (6 or more)".
- Postman folders `Discount rules (admin)` and `Orders (customer)`.
- Found in dev testing: `orders/management/commands/` was an empty package with no command in it. Removed.
- Found in review: two requests with the same `Idempotency-Key` could both pass the replay check; the second then waited for the stock lock and failed with 409 `insufficient_stock` once the first had taken the stock. The order row, which holds the key, is now inserted before the stock locks: the second request waits on the unique index, gets the duplicate-key error, and replays the first order (T5-39).
- Found in review: margin used the list price, so discounts were ignored. Line margin is now `(line_total - line_cost) / line_total`, and the admin order adds `margin_percent` from `grand_total` and `total_cost`. A line or order with no revenue has no margin (`null`) (T5-37, T5-38).

## Review checklist

- [x] Prices and costs come from the server only.
- [x] Stock changes go through task 04's service.
- [x] Customer serializers have no cost fields.
- [x] Bills read snapshots and never recalculate.
- [x] Locks are taken in id order.
- [x] The idempotency key is claimed before any stock lock.
- [x] Margins use revenue after discounts.

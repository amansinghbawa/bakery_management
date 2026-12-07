# 04. Inventory

**Goal:** the only stock-changing service, used by admin adjustments and by order placement, and one admin endpoint to restock or correct a bakery item's stock.

**Depends on:** 03
**Branch:** `feature/inventory`

## Subtasks

- [x] 4.1 `inventory/services.py: adjust_stock()`. Takes a bakery item and a whole, non-zero delta. Locks the row with `select_for_update()` in a transaction, rejects a result below zero with 409 `insufficient_stock`, and updates `stock_quantity`.
- [x] 4.2 `POST /admin/bakery-items/{id}/stock/` with body `{"delta": 12}` (negative to correct).
- [x] 4.3 Expose an internal `deduct_stock()` for task 05 that uses the same locking path. Document that nothing else writes `stock_quantity`.
- [x] 4.4 Declare `required_codes`: `inventory.adjust`.

## Acceptance

- A restock adds to the item's stock.
- An adjustment that would go below zero is rejected and leaves the stock unchanged.
- Customers cannot adjust stock.

## Test cases

| ID | Layer | Case | Expected |
|---|---|---|---|
| T4-01 | service | Restock +10 | Stock +10 |
| T4-02 | service | Adjustment of -15 on stock 10 | Rejected; stock unchanged at 10 |
| T4-03 | service | `delta = 0` | Rejected |
| T4-05 | service | Restock, adjust, deduct in sequence | Adjustments and deductions combine to the expected stock |
| T4-06 | service | Two concurrent -6 on stock 10 (PostgreSQL only) | One succeeds; stock 4 |

## Notes

- Tests T4-01 to T4-03, T4-05, and T4-06 are in `inventory/tests/`, with API cases for the endpoint (restock, below zero, zero and fractional deltas). T4-06 (concurrent deductions) runs only on PostgreSQL: it is skipped on SQLite and runs in Docker (`docker compose run --rm web python manage.py test --settings=config.settings.test`).
- The `inventory` app has no models: stock is `BakeryItem.stock_quantity`. Ingredient stock is not tracked (`plan.md` section 4.1).
- Admin stock changes below zero return 409 `insufficient_stock`. Item deltas must be whole units; a zero or fractional delta is 400.
- The shared exception handler now maps `DomainError` (for example `insufficient_stock`) and Django `ValidationError` from services to the standard error shape.
- `seed_demo` loads opening stock through `adjust_stock`.
- Postman folder `Inventory (admin)`.
- Found in dev testing: the stock endpoint returned `stock_quantity`, and the 409 details returned `available` and `requested`, as strings, while the product list and the order 409 use integers. All are integers now, and the API test checks the types.

## Review checklist

- [x] `stock_quantity` is written only inside `inventory/services.py`.
- [x] The row lock and the counter update share one transaction.

# 04. Inventory

**Goal:** an append-only stock ledger, the only stock-changing service, admin adjustments, a stock summary with low-stock flags, and a movement history.

**Depends on:** 03
**Branch:** `feature/inventory`

## Subtasks

- [x] 4.1 `InventoryMovement` model: target type, exactly one of `bakery_item` or `ingredient`, non-zero `delta`, reason (`RESTOCK`, `ADJUSTMENT`, `ORDER`, `CANCEL_REVERSAL`), optional order, actor, `created_at`.
- [x] 4.2 `inventory/services.py: adjust_stock()`. Locks the row, rejects results below zero, updates the counter, and writes the ledger row in the same transaction.
- [x] 4.3 `POST /admin/bakery-items/{id}/stock/` and `POST /admin/ingredients/{id}/stock/` with body `{"delta", "reason"}`. `reason` accepts `RESTOCK` or `ADJUSTMENT` only.
- [x] 4.4 `GET /admin/inventory/`: summary of all items and ingredients with a low-stock flag. Threshold from `INVENTORY_LOW_STOCK_THRESHOLD`.
- [x] 4.5 `GET /admin/inventory/movements/`: paginated, filterable by item, ingredient, and date range.
- [x] 4.6 Expose an internal `deduct_stock()` for task 05 that uses the same locking path. Document that nothing else writes `stock_quantity`.
- [x] 4.7 Test helper `assert_ledger_matches_counter(obj)`.
- [x] 4.8 Declare `required_codes`: `inventory.adjust`, `inventory.view`, `inventory.view_ledger`.

## Acceptance

- A restock writes one movement with the actor.
- An adjustment that would go below zero is rejected and leaves no trace.
- The summary lists items at or below the threshold.

## Test cases

| ID | Layer | Case | Expected |
|---|---|---|---|
| T4-01 | service | Restock +10 | Stock +10; one `RESTOCK` movement with actor |
| T4-02 | service | Adjustment of -15 on stock 10 | Rejected; stock 10; no movement |
| T4-03 | service | `delta = 0` | Rejected |
| T4-04 | service | Movement with both `bakery_item` and `ingredient` set | `IntegrityError` |
| T4-05 | service | Restock, adjust, deduct in sequence | Counter equals sum of ledger deltas |
| T4-06 | service | Two concurrent -6 on stock 10 (PostgreSQL only) | One succeeds; stock 4 |
| T4-07 | api | Summary with one item at threshold and one above | Only the first flagged |
| T4-08 | api | Movements filtered by date range | Only in-range rows |
| T4-09 | api | Customer `GET /admin/inventory/movements/` | 403 |
| T4-10 | api | Restock an ingredient | Ingredient stock +delta; ledger row with `ingredient` set |
| T4-11 | api | Movements list with 25 rows | 20 per page |
| T4-12 | api | Summary query count with 2 and 20 items | Same count |

## Notes

- Tests T4-01 to T4-12 are in `inventory/tests/`. T4-06 (concurrent deductions) runs only on PostgreSQL: it is skipped on SQLite and runs in Docker (`docker compose run --rm web python manage.py test --settings=config.settings.test`). Log: `test-results/task-04-inventory.log`.
- `inventory/tests/test_stock_writes.py` fails if any module other than `inventory/services.py` writes `stock_quantity`.
- Admin stock changes below zero return 409 `insufficient_stock`. Admin endpoints accept only `RESTOCK` and `ADJUSTMENT`. Item deltas must be whole units.
- The movement model refuses updates and deletes (`save`/`delete` raise). There is no update or delete endpoint.
- Movement date filters are business dates in `BUSINESS_TIMEZONE` (Asia/Kolkata).
- The shared exception handler now maps `DomainError` (for example `insufficient_stock`) and Django `ValidationError` from services to the standard error shape.
- `seed_demo` now loads opening stock through `adjust_stock`, so the ledger invariant holds for demo data.
- `INVENTORY_LOW_STOCK_THRESHOLD` (default 10) applies to items and ingredients alike. Ingredient units differ (grams, pieces), so a per-ingredient threshold is a possible follow-up.
- The `order` link on movements is added in task 05 with the orders app.
- Postman folder `Inventory (admin)`. Run log: `test-results/task-04-inventory.postman.log`.

## Review checklist

- [x] `stock_quantity` is written only inside `inventory/services.py`.
- [x] Ledger write and counter update share one transaction.
- [x] The movement log is append-only (no update or delete endpoint).

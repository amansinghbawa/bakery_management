# Stock changes and order placement

**Rule.** Only `inventory/services.py` writes `stock_quantity`. A test (`inventory/tests/test_stock_writes.py`) fails the build if any other module does.

**Ledger.** Every change writes one `InventoryMovement` row in the same transaction as the counter update. Invariant: stock equals the sum of the item's ledger deltas. Movements refuse updates and deletes.

**Placing an order** (`orders/services.py`):
1. Merge duplicate items; enforce 1 to 100 units per item and at most 50 lines.
2. Idempotency: the same key and payload within 24 hours returns the original order; a different payload is 409.
3. Lock the items with `SELECT ... FOR UPDATE`, ordered by id, so two orders never wait on each other in opposite order (no deadlock).
4. Check every line before writing anything. Any short line rejects the whole order with all failing lines listed.
5. Price from the server, discounts from the pure engine, cost snapshot from current ingredient costs.
6. Write the order and lines, then deduct stock through `deduct_stock`, which writes one `ORDER` movement per line linked to the order.

A parallel request with the same key hits the unique constraint; the service reloads the winner and returns it (T5-23, PostgreSQL only).

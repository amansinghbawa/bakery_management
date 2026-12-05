# Stock changes and order placement

**Rule.** Inventory is the finished-goods counter on each bakery item (`BakeryItem.stock_quantity`). Only `inventory/services.py` writes it. The admin endpoint (`POST /api/v1/admin/bakery-items/{id}/stock/`), the Django Admin "Restock" action, and order placement all go through it.

**The service.** `adjust_stock(target, delta)` takes a whole, non-zero delta (positive to restock, negative to correct). In one transaction it locks the item row with `select_for_update()`, refuses a result below zero with 409 `insufficient_stock`, and updates the counter. `deduct_stock()` is the same path with a negative delta, used by order placement. A rejected change leaves the stock as it was (T4-02).

| Option | For | Against |
|---|---|---|
| Each caller updates the counter itself | Fewest modules | Locking and the below-zero check repeated in several places |
| **One locked service (chosen)** | One place for the lock and the check; orders and admins share it | Every writer must go through the service |

**Placing an order** (`orders/services.py`):
1. Merge duplicate items; enforce 1 to 100 units per item and at most 50 lines.
2. Idempotency: the same key and payload within 24 hours returns the original order; a different payload is 409.
3. Lock the items with `SELECT ... FOR UPDATE`, ordered by id, so two orders never wait on each other in opposite order (no deadlock).
4. Check every line before writing anything. Any short line rejects the whole order with all failing lines listed, and no item's stock changes (T5-14).
5. Price from the server, discounts from the pure engine, cost snapshot from current ingredient costs.
6. Write the order and lines, then deduct stock for every line through `deduct_stock` (T5-13).

A parallel request with the same key hits the unique constraint; the service reloads the winner and returns it (T5-23, PostgreSQL only). Two concurrent deductions cannot take the stock below zero (T4-06, PostgreSQL only).

**How this was decided.** Stock safety came from the developer's plan cross-check (P2), with the options weighed before any model was written (D06, D07).

# Discounts, money, and snapshots

## Discount rules

**Shape.** A rule targets all items, a category, or one item. It has a type (`PERCENT` or `FIXED`), a value, a `min_quantity`, a `min_order_total`, optional dates, and a priority.

**Decisions.**

| Question | Options | Chosen | Why |
|---|---|---|---|
| Where does the logic live? | In the view, in the model, or in a pure function | Pure function (`discounts/engine.py`), no ORM | Unit tests run without a database (T5-01 to T5-11); the order service passes plain data in |
| More than one rule matches a line | Stack them, pick the biggest saving, or pick by priority | Highest priority wins; ties go to the lower id | Admins control the outcome; no surprise compounding; the bill names one rule |
| What is `min_order_total`? | A separate order-level discount, or a condition on the rule | Condition on the rule (threshold) | An order-level step would need its own fields (D04). One rule shape and one engine path |
| Which subtotal meets the threshold? | Before or after discounts | Before | Otherwise the result depends on the order rules are applied in |
| `FIXED` larger than the price | Allow a negative line, or cap | Capped at the line's gross amount | A bill line can never go below zero |

## Money

- `Decimal` everywhere. Costing rejects floats: a float raises `TypeError` instead of being converted (test `test_float_is_rejected`).
- Rounding once per line, to 2 places, `ROUND_HALF_UP`. Rounding per unit and then multiplying gives different totals on large quantities.
- The client never sends a price. A `unit_price` in the request body is ignored (T5-19).
- Cost price is **derived**, never stored on the item: batch cost is the sum of `cost_per_unit × pct / 100 × batch_size`, divided by `units_per_batch` (`catalog/costing.py`). A stored cost goes stale the moment an ingredient price changes.

## Snapshots

Each order line stores what was true at the time of sale: `unit_price`, `line_discount`, `rule_name`, `unit_cost`, `line_cost`.

| Without snapshots | With snapshots |
|---|---|
| A price change rewrites old bills | Old bills stay as issued (T5-35) |
| Margin reports change when milk gets dearer | Margin uses the cost on the day of sale (T5-24) |
| A deleted or renamed rule leaves a bill line unexplained | The bill shows the rule name it was sold under |

Bills are rendered from these snapshots and never recalculated. Customers never see cost fields (T5-25); admins see cost and margin (T5-26).

## Business timezone

Timestamps are stored in UTC. Discount `valid_from` and `valid_until` are calendar dates in `BUSINESS_TIMEZONE` (`Asia/Kolkata`). "Today" is computed once per request (`discounts/dates.py`), so a rule cannot be valid for one line and expired for the next in the same order. A promotion ending on the 31st ends at local midnight, not at 05:30 the next morning (T5-32).

**How this was decided.** The snapshot and timezone items came from the "what else should we consider" prompt (P5), where Claude listed improvements with reasons and the developer picked these two. The threshold rule came from the developer's plan cross-check (P2).

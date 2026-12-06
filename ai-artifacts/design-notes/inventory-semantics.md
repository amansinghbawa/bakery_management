# What an order deducts from

**Question.** The brief says "manage inventory" and "a successful order deducts the correct quantities". It does not say whether the quantities are finished bakery items or the ingredients in their recipes.

**Why it matters.** It decides which rows are locked on every order, what "insufficient stock" means, and whether recipe percentages need absolute quantities.

| Option | How it works | For | Against |
|---|---|---|---|
| **Finished items (chosen)** | `BakeryItem.stock_quantity` drops by the ordered quantity | Customers buy items; one table to lock; stock errors are easy to explain on a bill | Ingredient stock is not tracked |
| Ingredients | Each unit deducts `batch_size × pct / 100 ÷ units_per_batch` from each recipe ingredient | Recipes drive stock | Percentages alone give no quantity; fractional units per sale; a 409 would name milk, not cake; more rows locked per order |
| Both | Items and ingredients drop together | Complete | Two stock rules to keep consistent; double lock contention |

**Chosen.** Finished items. Ingredients stay catalog data for recipes and costing; their stock is not tracked, because the brief does not need it.

**Kept open.** The model stores `batch_size` and `units_per_batch` on each item, which is what ingredient deduction would need. Adding it means a stock column on ingredients and one more loop inside `deduct_stock()`, under the same lock and in the same transaction. The assumption is open question 1 in `plan.md` section 13, so the reviewer can say which reading they meant.

**How this was decided.** The ambiguity was identified at the planning stage (P1), and the options were weighed before any model was written. The developer chose finished items with the extension path, and recorded the choice as an explicit assumption in the plan rather than leaving it implicit in the code.

**Where.** `inventory/services.py` (`adjust_stock`, `deduct_stock`), `orders/services.py`. Tests T4-05, T5-13, T5-14.

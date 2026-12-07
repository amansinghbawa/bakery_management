# 03. Catalog

**Goal:** ingredients, bakery items, recipes with percentage validation, derived cost and selling price, admin APIs, and the public product list.

**Depends on:** 01, 02
**Branch:** `feature/catalog`

## Subtasks

- [x] 3.1 `Ingredient` model: unique name, unit choice (`g`, `ml`, `piece`), `weight_in_gm > 0` (weight of one unit; 1 for g), `cost_per_unit >= 0` (check constraints), `is_active`. Ingredients carry no stock.
- [x] 3.2 `BakeryItem` model: unique name, category, description, `batch_size > 0` (grams), `units_per_batch > 0`, `selling_price >= 0`, `stock_quantity >= 0`, `is_active`.
- [x] 3.3 `RecipeLine` model: unique on (item, ingredient), percentage between 0.01 and 100 with at most two decimals.
- [x] 3.4 `catalog/validators.py`: `validate_recipe_percentages()`, `validate_whole_pieces()`, and `validate_weight_in_gm()`, used by the API serializers and the admin.
- [x] 3.5 `catalog/costing.py` (pure): `line_amount()`, `batch_cost()`, `cost_price()`, `piece_percentages()`, `margin_percent()`.
- [x] 3.6 Serializers: `IngredientSerializer`, `BakeryItemAdminSerializer` (nested recipe, cost, margin), `ProductPublicSerializer` (no cost, no ingredients).
- [x] 3.7 Admin endpoints: `/admin/ingredients/`, `/admin/bakery-items/`, and `PUT /admin/bakery-items/{id}/recipe/` (in a transaction).
- [x] 3.8 Public `GET /products/` and `GET /products/{id}/`, active items only, paginated. Optional: `category` and `search` filters.
- [x] 3.9 Deactivate action on items and ingredients. Hard delete is blocked once an item has order lines (enforced in 05).
- [x] 3.10 Declare `required_codes` on every view.

## Acceptance

- Admin creates an ingredient, then an item with a recipe totalling 100.00. The detail response shows percentages, cost price, and selling price.
- A recipe totalling 99.99 is rejected with a field error.
- The public product list has no cost or ingredient fields.

## Test cases

| ID | Layer | Case | Expected |
|---|---|---|---|
| T3-01 | unit | Recipe totalling 100.00 | Valid |
| T3-02 | unit | Recipe totalling 99.99 and 100.01 | Validation error with details |
| T3-03 | unit | Percentage 0 or negative | Validation error |
| T3-04 | unit | Duplicate ingredient in recipe | Validation error |
| T3-05 | unit | Empty recipe | Validation error |
| T3-06 | unit | Percentage with three decimals (`33.333`) | Validation error |
| T3-07 | unit | One ingredient at 100%, cost 2.00 per g, batch 500 g, 50 units | Cost price `20.00` |
| T3-08 | unit | Flour 60%, eggs 20% (50 g each), milk 20% (1.03 g per ml) of 1000 g | 4 eggs; batch cost `63.65` (hand-calculated, exact `Decimal`) |
| T3-09 | unit | Selling price 30.00, cost 20.00 | Margin `33.33` |
| T3-10 | unit | Selling price 0 | Margin `0`, no exception |
| T3-11 | api | Admin creates an item with an ingredient id that does not exist | 400 |
| T3-12 | api | Admin creates an ingredient with negative cost | 400 |
| T3-13 | api | Admin item detail | Includes percentages, `cost_price`, `selling_price`; each line's unit, weight, and amount |
| T3-14 | api | Public product list response | No `cost*` or `ingredients` keys |
| T3-15 | api | Public list with one inactive item | Inactive item absent |
| T3-16 | api | Customer `GET /admin/bakery-items/` | 403 |
| T3-17 | service | Recipe replacement that fails validation | Old recipe intact |
| T3-19 | api | Duplicate item name | 400, not 500 |
| T3-20 | api | Anonymous `GET /products/` | 401 |
| T3-21 | api | Admin saves a recipe that uses a deactivated ingredient | 400; item not created |
| T3-22 | service | Edit an item from a copy read before a stock change | The edit is saved; stock keeps the newer value |
| T3-23 | api | Recipe of flour 40%, eggs 20% (50 g), milk 40% (1.03 g per ml) in 1000 g, 20 units | Amounts 400 g, 4 pieces, 388.350 ml; cost price `3.37` |
| T3-24 | api | Change the unit or weight of an ingredient used in a recipe; of an unused one | 400; 200 |
| T3-25 | concurrency | `PATCH` an item while an uncommitted stock change holds its row (PostgreSQL) | The edit waits; stock and response show the new stock |
| T3-26 | concurrency | Two recipe replacements while an order holds the item (PostgreSQL) | Both wait, then run in turn; both 200; one complete recipe saved |
| T3-27 | api | Create ingredients: piece without a weight, g at 2 g, piece at 0 g; piece at 50 g; g without a weight | 400, 400, 400; 201; 201 with `weight_in_gm` 1 |
| T3-28 | api | Eggs at 3.00% of 1000 g (0.6 egg), on create and on recipe replacement | 400 naming the nearest valid percentages (`5.00% (1)`); nothing saved |
| T3-29 | api | Change the batch size of an item with 4 eggs at 20%: to 1100 g (4.4 eggs), to 1250 g (5 eggs) | 400; 200 |

## Notes

- Tests T3-01 to T3-17 and T3-19 to T3-29 are in `catalog/tests/`; T3-25 and T3-26 (`test_concurrency.py`) run only on PostgreSQL (plus extra cases: rounding, float rejection, piece percentages, constant query count for the item list, filters, read-only stock, deactivate).
- Postman folders `Catalog (admin)` and `Products (customer)`.
- `seed_demo` creates demo_admin, demo_customer, ingredients, and items for manual and Postman runs. It refuses to run with `DEBUG` off unless `--force`.
- Item `stock_quantity` is read-only in the catalog API. Task 04 adds the stock endpoint.
- Found in review: read-only stock in the serializer was not enough. Saving an item wrote every column, so an edit made from a copy read before a concurrent order wrote the old stock back. `BakeryItem.save()` now leaves `stock_quantity` out of any save of an existing item unless `update_fields` names it (only `inventory.services` does), and item edits run on a copy read under the item's row lock (T3-22, T3-25).
- Found in review: recipe costing was ambiguous when a recipe mixed g, ml, and pieces: a percentage of one batch size meant 50 eggs where 50 g was meant. Percentages stay the input and still total 100.00. The batch size is now a weight in grams, and each ingredient states the weight of one unit (`weight_in_gm`, 1 for g), so a line's grams convert into ml or pieces before its cost per unit applies. Piece lines must give whole pieces: the percentage must be the two-place rounding of a whole count, the error lists the nearest valid values, and a batch size change that breaks this is rejected. An ingredient's unit and weight are fixed while recipes use it (T3-08, T3-23, T3-24, T3-27 to T3-29).
- Found in review: recipe replacement did not lock the item, so two replacements could interleave and fail with a duplicate line (500). It now takes the item's row lock first, like other item changes and order placement (T3-26).
- Found in dev testing: a deactivated ingredient could still be used in a new recipe, because the recipe serializer accepted any ingredient. Recipes are now checked for active ingredients (T3-21).
- Full `PUT` on an item returns 405. `PUT` is used only for `.../recipe/`.
- Deleting an item with order lines returns 409 `item_in_use` (protected foreign key, task 05).

## Review checklist

- [x] One validator for percentages, used by the API and the admin.
- [x] Pieces are always whole; ml and pieces are costed in their own unit through `weight_in_gm`.
- [x] Cost is derived, not stored on the item.
- [x] No `float` in costing.
- [x] Every item change (edit, recipe replacement) takes the item's row lock; only `inventory.services` writes stock.

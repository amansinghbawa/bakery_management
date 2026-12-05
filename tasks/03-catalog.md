# 03. Catalog

**Goal:** ingredients, bakery items, recipes with percentage validation, derived cost and selling price, admin APIs, and the public product list.

**Depends on:** 01, 02
**Branch:** `feature/catalog`

## Subtasks

- [x] 3.1 `Ingredient` model: unique name, unit choice (`g`, `ml`, `piece`), `cost_per_unit >= 0`, `stock_quantity >= 0` (check constraint), `is_active`.
- [x] 3.2 `BakeryItem` model: unique name, category, description, `batch_size > 0`, `units_per_batch > 0`, `selling_price >= 0`, `stock_quantity >= 0`, `is_active`.
- [x] 3.3 `RecipeLine` model: unique on (item, ingredient), percentage between 0.01 and 100 with at most two decimals.
- [x] 3.4 `catalog/validators.py`: `validate_recipe_percentages()`, used by the API serializer and the admin form.
- [x] 3.5 `catalog/costing.py` (pure): `batch_cost()`, `cost_price()`, `margin_percent()`.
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
| T3-08 | unit | Three ingredients, fixed fixture | Exact `Decimal` match to a hand-calculated value |
| T3-09 | unit | Selling price 30.00, cost 20.00 | Margin `33.33` |
| T3-10 | unit | Selling price 0 | Margin `0`, no exception |
| T3-11 | api | Admin creates an item with an ingredient id that does not exist | 400 |
| T3-12 | api | Admin creates an ingredient with negative cost | 400 |
| T3-13 | api | Admin item detail | Includes percentages, `cost_price`, `selling_price` |
| T3-14 | api | Public product list response | No `cost*` or `ingredients` keys |
| T3-15 | api | Public list with one inactive item | Inactive item absent |
| T3-16 | api | Customer `GET /admin/bakery-items/` | 403 |
| T3-17 | service | Recipe replacement that fails validation | Old recipe intact |
| T3-18 | service | Admin item detail with 2 and 10 recipe lines | Same query count (`assertNumQueries`) |
| T3-19 | api | Duplicate item name | 400, not 500 |
| T3-20 | api | Anonymous `GET /products/` | 401 |

## Notes

- Tests T3-01 to T3-20 are in `catalog/tests/` (plus extra cases: rounding, float rejection, filters, read-only stock, deactivate). Log: `test-results/task-03-catalog.log`.
- Postman folders `Catalog (admin)` and `Products (customer)`. Run log: `test-results/task-03-catalog.postman.log`.
- `seed_demo` creates demo_admin, demo_customer, ingredients, and items for manual and Postman runs. It refuses to run with `DEBUG` off unless `--force`.
- Item `stock_quantity` and ingredient `stock_quantity` are read-only in the catalog API. Task 04 adds the stock endpoints that write the ledger.
- Full `PUT` on an item returns 405. `PUT` is used only for `.../recipe/`.
- Deleting an item with order lines returns 409 `item_in_use` (protected foreign key, task 05).
- Unverified customers get 403 `email_not_verified` on products, as the unverified bundle holds only `users.view_self`.

## Review checklist

- [x] One validator for percentages, used by the API and the admin.
- [x] Cost is derived, not stored on the item.
- [x] No `float` in costing.

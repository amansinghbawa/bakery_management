# Decision Log

Every decision that shaped the build, in the order it was made. Each entry says who raised it, what the options were, what was chosen and why, and where the result can be checked.

**Who** column:
- **Developer**: the developer asked for it or made the call.
- **Developer, from options**: the developer asked for options with trade-offs (Claude listed them) and chose.
- **Developer's checks**: settled by a check the developer required: the plan cross-check, the task test tables, or the live run at the end of every task (D12).

Prompt numbers (`P<n>`) refer to [`prompt-log.md`](prompt-log.md).

## Summary

| ID | Decision | Who | Prompt |
|---|---|---|---|
| D01 | Plan, design, and tasks before any code | Developer | P1, P4, P6 |
| D02 | Orders deduct finished item stock, not ingredients; assumption recorded | Developer, from options | P1 |
| D03 | Discount rules as the additional feature | Developer, from options | P1 |
| D04 | `min_order_total` is a threshold, not a discount | Developer's checks (plan cross-check) | P2 |
| D05 | Permission codes in role bundles, default deny | Developer | P3 |
| D06 | Stock counter changed only through one locked service | Developer, from options | P2 |
| D07 | Lock rows in id order, reject the whole order on any short line | Developer, from options | P2 |
| D08 | Idempotency key on order placement | Developer, from options | P2 |
| D09 | Cost snapshots and a business timezone for discount dates | Developer, from options | P5 |
| D10 | Trim the plan to what the brief needs | Developer | P7 |
| D11 | One stacked branch per task | Developer | P1, P6 |
| D12 | Every task runs live (Postman with newman, curl) as well as unit tests | Developer | P11, P12 |
| D13 | ADMIN does not hold customer-facing codes | Developer's checks (permission matrix) | P18 |
| D14 | Redact secrets in every log, including access and dev server logs | Developer's checks (log review, live run) | P18 |
| D15 | Image must not depend on host file modes | Developer's checks (Docker run on the developer's machine) | P19 |
| D16 | Final plan in `chore/bootstrap`; each Django app created in its own task branch | Developer | P6 |
| D17 | Recipes stay in percentages; ingredients state the weight of one unit; piece lines give whole pieces | Developer, from options (assignment review) | P22 |

## Entries

### D01. Plan, design, and tasks before any code

- **Context.** The brief asks for a `plan.md` and a follow-up discussion where every part must be explained. Code generated straight from a brief is hard to defend line by line.
- **Options.** (a) Start coding and document after. (b) Plan, then design, then tasks with test tables, then code.
- **Chosen.** (b). `plan.md` → `plan/design.md` → `plan/tasks/01` to `plan/tasks/09` with 111 planned test cases, then code from task 01.
- **Why.** Each layer was reviewed before the next was written, so gaps were closed in prose (see [`reviews/plan-review.md`](reviews/plan-review.md)) instead of in code. The test tables also gave a done condition for each task.
- **Check.** Commits `68f6949` to `bb45ad8` contain only documents; the first code commit is `4709432`.

### D02. Orders deduct finished item stock

- **Context.** The brief says "manage inventory" and "a successful order deducts the correct quantities". It does not say from what.
- **Options.**
  | Option | For | Against |
  |---|---|---|
  | **Deduct finished items (chosen)** | Customers buy cakes, not milk; simple and testable | Ingredient stock is not tracked |
  | Deduct ingredients per order | Matches a "recipe drives stock" reading | Percentages alone give no absolute quantity; needs a batch definition and partial-unit rounding |
  | Both | Most complete | Two stock rules to keep consistent, more lock contention |
- **Chosen.** Finished items. The model keeps `batch_size` and `units_per_batch`, so ingredient deduction can be added in the same service.
- **Why.** It is the reading that fits the customer flow, and it keeps the stock path to one table. The ambiguity was not hidden: it is open question 1 in `plan.md` section 13.
- **Check.** [`design-notes/inventory-semantics.md`](design-notes/inventory-semantics.md); T4-05, T5-13, T5-14.

### D03. Discount rules as the additional feature

- **Options.** Discount rules, or the best-selling product report.
- **Chosen.** Discount rules. Best seller kept as a fallback and listed in the roadmap.
- **Why.** Discounts touch the order and bill path, so they show more design (priority, thresholds, dates, snapshots) and are testable as a pure function. A best-seller report is one aggregate query.
- **Check.** `discounts/engine.py`; T5-01 to T5-11.

### D04. `min_order_total` is a threshold

- **Context.** The developer's cross-check of the draft plan against the brief (P2) found that an order-level discount step had no model field to store it.
- **Chosen.** A rule with `min_order_total` applies to its lines only when the pre-discount subtotal reaches the value.
- **Why.** One rule shape, one engine path, and the subtotal is computed before any discount, so the result does not depend on rule order.
- **Check.** Correction recorded in `plan.md` section 11; [`design-notes/discounts-and-money.md`](design-notes/discounts-and-money.md).

### D05. Permission codes in role bundles

- **Context.** The developer asked for grouped permissions per role (P3), instead of a single admin check.
- **Options.**
  | Option | For | Against |
  |---|---|---|
  | `role == ADMIN` checks (`IsAdminRole`) | Smallest | Rules are spread across views; nothing names what each role may do |
  | Django groups and model permissions | Built in | Per-model CRUD does not match actions like "place order" or "view own orders"; stored in the database, so drift between environments |
  | **Codes in code, bundled per role (chosen)** | Actions named in business terms; bundles reviewed in one file; testable | A small custom permission class |
- **Chosen.** Views declare `required_codes` per action; `HasCodes` denies anything undeclared. Two roles, ADMIN and CUSTOMER.
- **Check.** [`design-notes/permissions.md`](design-notes/permissions.md); T2-21, T7-02.

### D06. Stock counter changed only through one locked service

- **Context.** The brief asks admins to manage inventory, and its tests require that a successful order deducts the correct quantities and that a rejected order leaves inventory unchanged.
- **Options.**
  | Option | For | Against |
  |---|---|---|
  | Each caller (order service, admin API, Django Admin) updates the counter itself | Fewest modules | Locking and the below-zero check repeated in several places, and easy to get wrong in one |
  | **Counter changed only through one service (chosen)** | One place for the row lock and the below-zero check; orders and admins share it | Every writer must go through the service |
- **Chosen.** `BakeryItem.stock_quantity` is the stock. `inventory/services.py` (`adjust_stock`, `deduct_stock`) is the only code that writes it: it locks the row with `select_for_update()` in a transaction and refuses a result below zero (409). The admin endpoint, the Django Admin "Restock" action, and order placement all call it.
- **Why.** It covers what the brief asks for with the least to explain.
- **Check.** [`design-notes/stock-and-orders.md`](design-notes/stock-and-orders.md); T4-01 to T4-03, T4-05, T4-06, T5-13, T5-14.

### D07. Locking and all-or-nothing orders

- **Chosen.** `select_for_update()` on the order's items, ordered by id; every line is checked before anything is written; any short line rejects the order with every failing line listed.
- **Why.** Id order prevents two orders waiting on each other in opposite order. Checking first means a 409 never leaves a half-placed order.
- **Check.** T5-14; T4-06 and T5-23 on PostgreSQL.

### D08. Idempotency key on order placement

- **Context.** A client that times out and retries could place the same order twice and deduct stock twice.
- **Chosen.** `Idempotency-Key` header. Same key and payload within 24 hours returns the original order (200); a different payload is 409. Keys are cleared after 24 hours; the order stays.
- **Check.** T5-20 to T5-23; Postman `Orders` folder shows the replay and the conflict.

### D09. Cost snapshots and business timezone

- **Context.** From the "what else should we consider" list (P5).
- **Chosen.** Each order line stores `unit_cost` and `line_cost`; discount dates are calendar dates in `Asia/Kolkata`.
- **Why.** Margin reports stay correct after ingredient prices change, and a promotion ends at local midnight for everyone, not at UTC midnight.
- **Check.** T5-24, T5-32, T5-35.

### D10. Trim the plan

- **Context.** After P2 and P5 the plan had grown. The developer asked to keep only what is relevant (P7).
- **Chosen.** `requirement.md` reduced to what shapes the build, and only the features the brief asks for are planned. Scaling ideas (caching, read replicas, PgBouncer, Celery, 2FA) are listed in the roadmap (`plan.md` section 12), not built.
- **Why.** Each built item has to be explained in the follow-up, so the build stays within the brief.

### D11. One stacked branch per task

- **Chosen.** `chore/bootstrap` → `feature/accounts` → … → `docs/readme-postman`, each built on the previous; `dev` merges them.
- **Folded.** `feature/discounts` into `feature/orders`, `feature/pagination-and-healthz` into tasks 01 to 06, `docs/plan` into `chore/bootstrap`.
- **Why folded.** Each was too small or too entangled to stand alone: discounts have no caller until orders exist.
- **Check.** [`design-notes/branching-and-delivery.md`](design-notes/branching-and-delivery.md).

### D12. Live verification for every task

- **Context.** The developer asked for the Django Admin to be run live in task 03 (P11), and for the Postman collection to grow with each task (P12). Unit tests check functions; a live run checks the system as a user meets it.
- **Chosen.** Every task ends with the suite, `ruff`, the migration check, and a live run: newman for the API, curl scripts for the Django Admin.
- **Check.** Working rule in `plan/tasks/README.md`; the final collection has 41 requests and 74 assertions.

### D13 to D15. Settled by the developer's checks

Each was found by a check the developer required and fixed before submission. Details in [`reviews/bugs-caught.md`](reviews/bugs-caught.md).

| ID | What was built | Item |
|---|---|---|
| D13 | ADMIN bundle excludes `products.view_active`, `orders.place`, `orders.view_own`, as the plan's endpoint table says | 6 |
| D14 | Log redaction filter; gunicorn access log without query strings; `django.server` through the redacting handler | 7, 9 |
| D15 | `chmod -R a+rX /app` in the image build | 10 |

### D16. Final plan in bootstrap; each app in its own branch

- **Context.** With one branch per task (D11), each pull request is read against the branch before it.
- **Options.** (a) Create every app package in `chore/bootstrap`, so the settings list all apps from the first commit. (b) Bootstrap holds the plan and the shared foundation; each app is created in the branch of its task.
- **Chosen.** (b). `chore/bootstrap` holds the final development plan (`plan.md`, `requirement.md`, and `plan/` with the design, the concepts, and all nine task breakdowns), the project setup, the configuration, and the common code (error shape, pagination, money rounding, `TimeStampedModel`, health check). `accounts`, `catalog`, `inventory`, `discounts`, and `orders` are each created, with their `INSTALLED_APPS` entry, in the branch of the task that needs them. Common modules that serve one task arrive with it: the log redaction filter with hardening.
- **Why.** Each pull request introduces one app from its first file, so no diff refers to code that does not exist yet. The plan is settled before code, so later branches change only their own task's status and notes.
- **Custom user model.** Django needs `AUTH_USER_MODEL` before the first migration. `accounts` arrives in task 02 with the custom `User` in place, and bootstrap has no app models, so no database is ever built on the default user.
- **Check.** `git ls-tree -r --name-only chore/bootstrap` lists no app folders; each task pull request adds its app.

### D17. Recipe units: percentages with a weight per unit

- **Context.** The assignment review found recipe costing ambiguous across units: a line's grams were multiplied by a cost per millilitre or per egg (item 16 in [`reviews/bugs-caught.md`](reviews/bugs-caught.md)).
- **Options.** (a) Store a quantity per line in the ingredient's own unit and derive the percentage for display. (b) Keep the percentage as the input and give each ingredient the weight of one unit in grams. (c) A separate recipe entity with yields and unit conversions.
- **Chosen.** (b). `Ingredient.weight_in_gm` (1 for g, required for ml and piece) converts a line's share of the batch weight into its own unit before the cost per unit applies. A piece line must be the two-place rounding of a whole count of pieces; the API names the nearest valid values, and the Django Admin offers them as a dropdown. Unit and weight are fixed while a recipe uses the ingredient.
- **Why.** The brief asks for recipes as percentages that total 100%, so the percentage stays the input and the validation the brief describes stays as it is. (a) changes the input the brief defines; (c) adds an entity the brief does not need. The cost of (b): a percentage of a piece ingredient has to match a whole count, which the dropdown and the error message make practical.
- **Check.** T3-08, T3-23, T3-24, T3-27 to T3-29, T6-19 to T6-22; `seed_demo`'s Vanilla Sponge uses grams, ml, and pieces in one recipe.

# Bakery Management: Task Breakdown

Each task maps to a branch and a milestone in `plan.md` (section 10). Design details are in `design.md`.

## Tasks

| # | Task | Depends on | Branch | Status |
|---|---|---|---|---|
| 01 | [Project setup](01-project-setup.md) | none | `chore/bootstrap` | Done |
| 02 | [User auth](02-user-auth.md) | 01 | `feature/accounts` | Done |
| 03 | [Catalog](03-catalog.md) | 01, 02 | `feature/catalog` | Done |
| 04 | [Inventory](04-inventory.md) | 03 | `feature/inventory` | Done |
| 05 | [Orders and discounts](05-orders-and-discounts.md) | 03, 04 | `feature/orders` | Done |
| 06 | [Admin customisation](06-admin-customisation.md) | 02, 03, 04, 05 | `feature/django-admin` | Done |
| 07 | [Hardening and scalability](07-hardening-and-scalability.md) | 02, 05, 06 | `test/suite-hardening` | Done |
| 08 | [Docker and deployment](08-docker-and-deployment.md) | 01, 07 | `chore/docker` | Done (T8 cases need Docker) |
| 09 | [Documentation and submission](09-documentation-and-submission.md) | all | `docs/readme-postman` | Done |
| 10 | [Bill PDF by email](10-bill-pdf-email.md) | 05, 08 | `feature/bill-pdf-email` | Done (local) |

Branches are stacked in this order: `chore/bootstrap` → `feature/accounts` → `feature/catalog` → `feature/inventory` → `feature/orders` → `feature/django-admin` → `test/suite-hardening` → `chore/docker` → `docs/readme-postman`. The last branch holds the whole project. Task 10 is a follow-up feature on `feature/bill-pdf-email`, started from `docs/readme-postman`.

Task 06 started after 02 (user admin, admin login) and was finished after 05, once the catalog, inventory, and order models existed.

## Working rules

- All task breakdowns are written in `chore/bootstrap`, with the rest of the plan, before any code. Each task branch ticks its own task file and adds its notes when the task is done.
- One branch per task. Commit each subtask separately, with an imperative message.
- A task is done when all subtasks are checked, all its test cases pass, and its review checklist is signed off.
- Write the test cases before the implementation where practical.
- A task that adds or changes endpoints updates `postman/bakery.postman_collection.json` in the same branch: one folder per feature, with status and error-code assertions. Run it with `npx newman run postman/bakery.postman_collection.json -e postman/bakery.local.postman_environment.json` before merge.
- Test IDs are `T<task>-<nn>`. Layers: `unit` (pure functions, no database), `service` (business logic with the database), `api` (HTTP), `manual` (scripted or by hand).

## Global review checklist

Apply to every task before merge:

- [ ] No secrets, `.env` files, or PyCharm metadata committed.
- [ ] Money uses `Decimal`, never `float`.
- [ ] Every new view declares `required_codes` for each action.
- [ ] Customers never receive cost, ingredient, or other customers' data.
- [ ] Every list endpoint is paginated.
- [ ] Errors use the common error shape.
- [ ] `python manage.py test` passes, and `makemigrations --check` reports no changes.
- [ ] `ruff check` is clean.

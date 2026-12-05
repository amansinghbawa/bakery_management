# Bakery Management: Task Breakdown

Each task maps to a branch and a milestone in `plan.md` (section 10). Design details are in `design.md`.

## Tasks

| # | Task | Depends on | Branch | Status |
|---|---|---|---|---|
| 01 | [Project setup](01-project-setup.md) | none | `chore/bootstrap` | Implemented, pending review |
| 02 | [User auth](02-user-auth.md) | 01 | `feature/accounts` | Implemented, pending review |
| 03 | [Catalog](03-catalog.md) | 01, 02 | `feature/catalog` | Not started |
| 04 | [Inventory](04-inventory.md) | 03 | `feature/inventory` | Not started |
| 05 | [Orders and discounts](05-orders-and-discounts.md) | 03, 04 | `feature/orders`, `feature/discounts` | Not started |
| 06 | [Admin customisation](06-admin-customisation.md) | 02, 03, 04, 05 (incremental) | `feature/django-admin` | Not started |
| 07 | [Hardening and scalability](07-hardening-and-scalability.md) | 02, 05, 06 | `test/suite-hardening`, `feature/pagination-and-healthz` | Not started |
| 08 | [Docker and deployment](08-docker-and-deployment.md) | 01, 07 | `chore/docker`, `chore/security-scan` | Not started |
| 09 | [Documentation and submission](09-documentation-and-submission.md) | all | `docs/readme-postman`, `docs/plan` | Not started |

Task 06 is built alongside 03 to 05: register each model in the admin as it lands. Its final acceptance runs after 05.

## Working rules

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

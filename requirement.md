# Requirement: Bakery Management Application (Backend)

**Source:** `Bakery Management Application.docx`. This file keeps only what shapes the build. Each item points to its plan section (`plan.md`), design section (`plan/design.md`), and task (`plan/tasks/`).

**Scope:** backend only, Django with Django REST Framework. No frontend. Two roles: **Admin** and **Customer**.

## Functional requirements

| ID | Requirement | Role | Plan | Design | Task |
|---|---|---|---|---|---|
| R1 | Add ingredients, such as milk and eggs | Admin | §3 | §3 | 03 |
| R2 | Create bakery items (cakes, cupcakes, muffins) from catalog ingredients, each with a percentage | Admin | §3, §4 | §7 | 03 |
| R3 | View item details: ingredient percentages, cost price, selling price | Admin | §3 (cost derivation) | §7 | 03 |
| R4 | Manage inventory | Admin | §4.1, §4.2 | §10 | 04 |
| R5 | Register and log in | Customer | §5 | §5 | 02 |
| R6 | View the list of available products | Customer | §7 | §12 | 03 |
| R7 | Place an order and receive a bill | Customer | §4.2, §7 | §9, §11 | 05 |
| R8 | View own order history | Customer | §4.4, §7 | §9 | 05 |

## Must-haves

| ID | Requirement | Plan | Design | Task |
|---|---|---|---|---|
| M1 | Token auth (JWT) with role-based permissions. Customers cannot reach admin APIs | §5 | §5, §6 | 02, 07 |
| M2 | Django Admin configured for master data and configuration | §4.7 | §13 | 06 |
| M3 | Docker setup for running the application | §2 | §16 | 08 |
| M4 | One additional feature: **discount rules** (best-selling product not built) | §4.3 | §8 | 05 |
| M5 | Automated tests: unit (recipe percentage validation, multi-product bill totals, discount logic), inventory (correct deduction; rejected order leaves stock unchanged), API (customers blocked from admin; no access to other customers' orders) | §9 | §15 | 02–07 |

## Technical constraints

- Django with Django REST Framework.
- Database: SQLite locally, PostgreSQL in Docker. Both are allowed by the brief.
- Money is `Decimal`. The server sets all prices.

## Deliverables

| ID | Deliverable | Task |
|---|---|---|
| D1 | README: setup, API examples, test commands for local and Docker | 09 |
| D2 | Postman collection (preferred) | 09 |
| D3 | `plan.md` in the repository | Done |
| D4 | `ai-artifacts/`: prompts used and AI-generated design notes | 09 |
| D5 | Git: clear messages, sensible branch names, incremental commits (not one commit) | Branch per task; see `plan/tasks/README.md` |

## Evaluation criteria and where they are covered

| Criterion | Covered by |
|---|---|
| Database schema (models, relationships, constraints) | design §3 |
| API structure, formats, error handling | design §12 |
| Code organization and quality | design §2 |
| Documentation | task 09 |
| Git usage | `plan/tasks/README.md` working rules |
| Test quality (business rules, edge cases, access) | design §15, test tables in each task |

## Out of scope

- Frontend.
- Order cancellation, tax, multi-location stock (see plan §12 and §13).
- Rate limiting, account lockout, token blacklist and logout, Redis, a stock ledger with movement history, ingredient stock tracking, and an inventory summary. The brief does not ask for them; they are documented in the plan roadmap (plan §12), not built.
- Best-selling report (not chosen as the additional feature).

## Assumptions to confirm

These come from `plan.md` §13:

1. Orders deduct finished item stock. Ingredient stock is not tracked.
2. Currency and tax are not specified. The bill shows subtotal, discounts, and total.
3. Discount dates follow `Asia/Kolkata`.

# AI Artifacts

How AI (Claude) was used to build this project, and how its output was checked.

| File | What it holds |
|---|---|
| [`ai-collaboration.md`](ai-collaboration.md) | Start here. Phase by phase: what the developer did, what Claude did, the developer's checkpoint before moving on, and how AI proposals were accepted, refined, or deferred |
| [`decision-log.md`](decision-log.md) | All 21 decisions: who raised each, the options, the choice and the reason, and where to check it |
| [`prompt-log.md`](prompt-log.md) | One entry per significant prompt: what was asked, what came back, what was verified or changed, and the decisions it led to |
| [`design-notes/`](design-notes/) | The decisions that took real discussion, with an options table for each |
| &nbsp;&nbsp;[`inventory-semantics.md`](design-notes/inventory-semantics.md) | What an order deducts from: finished items or ingredients |
| &nbsp;&nbsp;[`permissions.md`](design-notes/permissions.md) | Permission codes and role bundles, and why not role checks or Django groups |
| &nbsp;&nbsp;[`stock-and-orders.md`](design-notes/stock-and-orders.md) | Ledger, locking, and the order placement steps |
| &nbsp;&nbsp;[`discounts-and-money.md`](design-notes/discounts-and-money.md) | Discount rule resolution, `Decimal` rules, snapshots, business timezone |
| &nbsp;&nbsp;[`hybrid-login-protection.md`](design-notes/hybrid-login-protection.md) | Login protection when Redis is down |
| &nbsp;&nbsp;[`branching-and-delivery.md`](design-notes/branching-and-delivery.md) | Stacked branches, commit rules, definition of done per task |
| [`reviews/plan-review.md`](reviews/plan-review.md) | Gaps closed in the draft plan before any code, and the runtime checks added beyond the document review |
| [`reviews/bugs-caught.md`](reviews/bugs-caught.md) | Issues in AI output caught by the developer's checks, and which check caught each |
| [`demo-script.md`](demo-script.md) | Walkthrough for the follow-up session |

## At a glance

| | |
|---|---|
| Prompts logged | 16 |
| Decisions recorded | 21 |
| Plan gaps fixed before code | 9 |
| Automated tests | 175 (2 PostgreSQL-only, skipped on SQLite) |
| Postman run | 52 requests, 93 assertions, 0 failed |
| Issues in AI output caught by the developer's checks | 13, all fixed before submission |

## Working method

1. **Plan before code.** The assignment document was turned into `plan.md`, then `plan/design.md`, then `plan/tasks/` with test case tables. Code started only after the plan was reviewed.
2. **One task, one branch.** Each task was implemented on its own branch with subtask-sized commits.
3. **Tests first-class.** Every task has a test table (T<task>-<nn>). Each task ends with the full suite, `ruff`, and the migration check passing.
4. **Live verification.** Unit tests are not the end. Each task was also run against a live dev server: the Postman collection with newman, and curl scripts for the Django Admin.
5. **Distrust the output.** AI-written code was treated as a draft. What the developer's checks caught in it is listed in `reviews/bugs-caught.md`.
6. **Decisions stay with the developer.** Claude was asked for options and trade-offs, not answers (P5, P6). Scope, risk acceptance, and the definition of done were the developer's calls (`ai-collaboration.md` section 2).
7. **Test against the intent, not the code.** The permission matrix was written from the plan's endpoint table. A test written from the code only confirms the code; one written from the plan checks it against the intent.

## Limits of this environment

Docker was not available in the AI sandbox. Compose files were validated with the Compose CLI, and the container start path was run directly (entrypoint, gunicorn, health check, cron). The developer then ran `docker compose up` on their own machine to confirm the image (item 13 in `reviews/bugs-caught.md`). The Docker test cases (T8-01 to T8-11) and the two PostgreSQL-only concurrency tests still need a run on a machine with Docker; CI runs the PostgreSQL tests.

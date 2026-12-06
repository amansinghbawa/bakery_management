# Prompt Log

One entry per significant prompt, in order. Prompts are summarised. "Verified / changed" says how the output was checked and what the developer's review changed. "Decisions" links to [`decision-log.md`](decision-log.md); item numbers link to [`reviews/bugs-caught.md`](reviews/bugs-caught.md).

## How prompts were written

| Practice | What it looked like | Where |
|---|---|---|
| **Specify before building** | Plans, design, and task tables with test cases came first. Code was requested only against a task file the developer had approved. | P1 to P7 |
| **Ask for options, keep the decision** | "What else should we consider, and why" returned trade-offs; the developer chose. | P5, D02, D03 |
| **Cross-check the AI against the source** | The draft plan was checked against the brief before design started. | P2, [`reviews/plan-review.md`](reviews/plan-review.md) |
| **Cut scope deliberately** | The plan was held to what the brief asks for. | P7, D10 |
| **Give constraints, not just goals** | Each build prompt named the task file, the test IDs to write first, and the rules that must hold (Decimal money, default deny, no cost data for customers). | P8, P9, P14 to P18 |
| **Demand evidence for "done"** | Test output from clean worktrees, newman runs, stored logs. A task was not ticked on the AI's word. | P10, P12, every build entry |
| **Test against the intent, not the code** | The permission matrix was written from the plan's endpoint table, so it could disagree with the code. It did (item 6). | P18, D13 |
| **Run it live** | Dev server, Django Admin, and Docker runs, because some bugs pass every unit test. | P11, P19, items 9 and 10 |
| **Review every diff** | Staged diff checked before each commit; one subtask per commit. | All build entries |
| **Rehearse the review** | Walked through the code as a reviewer would and ran every documented command as written, before submitting. | P21, items 11 to 14 |

## Log

### Planning

| # | Prompt (summary) | Output | Verified / changed | Decisions |
|---|---|---|---|---|
| 1 | Read the assignment `.docx` and create a plan as the requirement asks | First `plan.md`: scope, models, API, milestones | Read against the assignment line by line | D01, D02, D03 |
| 2 | Cross-check the plan against the brief; add scalability and security points | Pagination, idempotency, stock safety, indexes, container hardening | Found and fixed a `min_order_total` field gap and an unrestricted Django Admin | D04, D06, D07, D08 |
| 3 | Plan grouped permissions for roles, not role checks in views | Permission codes, role bundles, `HasCodes` default deny | Endpoint-by-role table added to `plan.md` section 5; later used as the source for the permission matrix | D05 |
| 4 | Show the implementation design | `plan/design.md`: data model, auth, costing, discounts, order algorithm | Each plan decision traced to a design section | D01 |
| 5 | What else should we consider, and why | Improvements with reasons and costs | Picked: cost snapshots, business timezone, idempotency key expiry. The rest went to the roadmap | D09 |
| 6 | Break the plan into tasks with subtasks and test cases; one branch per task | `plan/tasks/01` to `plan/tasks/09`, 111 test cases | Task order checked against dependencies; the final plan and common code placed in `chore/bootstrap`, each app in its own branch | D11, D16 |
| 7 | Keep only what is relevant to the brief; explain every concept used | `requirement.md` rewritten, `plan/concepts.md` | Scope held to the brief | D10 |

### Build

Each build prompt pointed at the task's file in `plan/tasks/`, which already held the subtasks, the test table, and the review checklist. The rules listed below are the ones each prompt stressed.

| # | Prompt (summary) | Output | Verified / changed | Decisions |
|---|---|---|---|---|
| 8 | Task 01. Settings split with no secrets in code; one error shape for every error; pagination capped; `/healthz/` that checks the database. No Django apps yet | Settings, error handler, pagination, `Decimal` helpers, health check | 10 tests; settings tested in subprocesses so each settings module loads cleanly | D16 |
| 9 | Task 02. Custom user before the first migration; registration always creates a CUSTOMER; one generic login error so usernames cannot be probed; every view declares `required_codes` | `accounts` app, JWT login and refresh, permission codes | 22 tests; staged diff checked before each commit | D05 |
| 10 | Show me test results for tasks 01 and 02, run from clean checkouts | Both branches run in fresh worktrees | 10 and 22 tests passing; no reliance on local state | — |
| 11 | Start the Django Admin work now, and run it against a live server, not only tests | Admin access rule, user admin; curl script against `runserver` | The developer's live admin run: customers refused even when marked staff | D12 |
| 12 | Keep a Postman collection in step with the code: one folder per feature, status and error-code assertions, updated in the same branch. Tidy `.gitignore` | Collection, environment, working rule in `plan/tasks/README.md` | newman run of the auth folder: 0 failed assertions | D12 |
| 13 | Docker files: non-root user, Postgres in Compose, no secrets in the image | Dockerfile, entrypoint, Compose, `.env.example` | Compose config validated; start path run; `.env.example` parsing checked, which caught inline comments being read as values (item 8) | — |
| 14 | Task 03. Write the T3 tests first. Money in `Decimal` only, floats rejected; recipes must total 100%; customers never see cost or ingredients; an item with orders is deactivated, not deleted | Catalog models and costing, admin and product endpoints, search and category filter, `seed_demo` | 50 tests. The tests caught floats being accepted (item 1) and a 403 where 405 was correct (item 2). Postman catalog and product folders: 0 failed | — |
| 15 | Task 04. Stock changes in one service only, row-locked, never below zero (409); the admin endpoint and orders both use it | `adjust_stock` and `deduct_stock`, stock endpoint | 61 tests; an API test caught a service error surfacing as 500 (item 3). Concurrency test kept for PostgreSQL | D06, D07 |
| 16 | Task 05. Prices from the server only; lock items in id order; reject the whole order if any line is short; idempotent replay returns the original order; bills from snapshots only; owners only, others get 404 | Discount rules and engine, order placement, bills, history, admin orders | 105 tests; T5-28 caught history sorted oldest first (item 4). Postman discount and order folders: 0 failed | D03, D04, D07, D08, D09 |
| 17 | Task 06. Finish the admin now that all models exist; the Restock action must use the same stock service as the API | Admin for catalog, inventory, discounts, read-only orders | 119 tests; T6-07 caught a Restock action that changed nothing (item 5); live admin run with curl | D06 |
| 18 | Task 07. Write the permission matrix from the plan's endpoint table, not from the code; review every log for secrets; coverage report | Matrix and hardening tests, log redaction, coverage config | 129 tests, 97% coverage. The matrix caught ADMIN holding customer codes (item 6); log review caught query strings in access logs (item 7); a live dev-server run caught tokens in the `runserver` log (item 9) | D13, D14 |
| 19 | Run the stack on my machine with `docker compose up` and show the container logs | Container start-up diagnosis | The developer's run caught the image depending on host file modes (item 10); fixed in the build, then the full suite ran on PostgreSQL | D15 |
| 20 | Task 09. README a reviewer can follow from a fresh clone; final Postman run; `ai-artifacts/` with every decision and every issue caught | README, final collection, these files | Fresh clone test (T9-01); full Postman run: 41 requests, 74 assertions, 0 failed | — |
| 21 | Walk through every module as a reviewer would, and run every documented command as written | Module-by-module notes and a list of findings | Four issues found in dev testing (items 11 to 14). Each fixed as a new commit in the branch where it started, with a test; suite at 131 | — |
| 22 | Fix the assignment review's points (stale stock on item edits, recipe costing across g, ml, and pieces, same-key race, lock order in restock, recipe replacement locking, margin after discounts). No new features; a regression test for each, on PostgreSQL where it is a race. For units: keep percentages as the input, as the brief asks; give each ingredient the weight of one unit in grams; a piece line must give whole pieces, with a dropdown of valid percentages in the Django Admin | One fix commit each in the catalog, orders, and admin branches, with tests; `weight_in_gm` on ingredients; whole-piece rule in the API and the admin | Each concurrency test was run against the previous code first and failed as the review described (stale stock 10, duplicate recipe line 500, `insufficient_stock`, `deadlock detected`); all pass after the fix. The developer chose the units design after comparing per-line quantities with percentages (D17). The admin dropdown's script was checked against the server's whole-piece values on 3005 batch and weight pairs. Suite at 153, all passing on PostgreSQL (items 15 to 20) | D17 |

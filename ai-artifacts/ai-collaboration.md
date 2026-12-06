# How AI Was Used, Phase by Phase

Claude worked as a pair programmer. The developer set direction, asked the challenging questions, and approved every plan and merge. Claude drafted documents, code, tests, and verification scripts, and ran them. This file shows the split of work and the developer's checkpoints between phases.

## 1. Phases

| Phase | Developer | Claude | Checkpoint before moving on | Output |
|---|---|---|---|---|
| Understand the brief | Shared the assignment `.docx`; asked for a plan | Read the brief; drafted `plan.md` | Plan read against the brief line by line (P1) | `plan.md` v1 |
| Challenge the plan | Cross-checked the draft against the brief; asked for grouped permissions, scalability, and security (P2, P3) | Revised the draft; added permissions, idempotency, stock safety | Gaps listed in [`reviews/plan-review.md`](reviews/plan-review.md) | `plan.md` v2 |
| Design | Asked for the implementation design (P4) | `plan/design.md`: data model, auth, costing, discount engine, order algorithm | Each plan decision traced to a design section | `plan/design.md` |
| Improve | Asked "what else, and why" (P5) | Listed options with trade-offs | Developer picked items; the rest went to the roadmap | Decision D09 |
| Reduce | Asked to keep only what is relevant (P7) | Rewrote `requirement.md`; wrote `plan/concepts.md` | Scope held to the brief; items the brief does not ask for listed as roadmap (D10) | Smaller scope |
| Break down | Asked for tasks with subtasks and test cases (P6) | `plan/tasks/01` to `plan/tasks/09`, 111 test cases | Task order checked against dependencies | Task files |
| Build | "Implement task NN against its task file", with the tests to write first and the rules that must hold (P8, P9, P14 to P18) | Code, tests, migrations, Postman folders, one branch per task | Suite, `ruff`, migration check, live run, review checklist | 9 branches |
| Verify live | Asked to run the admin and keep Postman current (P11, P12) | newman runs, curl scripts | 0 failed assertions before a task is ticked | Logs in `test-results/` |
| Containerise | Asked for Docker with Postgres, then ran it on their own machine (P13, P19) | Dockerfile, entrypoint, Compose | Compose config validated; developer's own `docker compose up` | Running stack |
| Document | Asked for README, Postman, ai-artifacts (P20) | README, these files | Fresh clone test (T9-01) | Documentation |

## 2. What the developer decided

These were not left to the AI:

- **Scope**: which improvements to build and which to defer (P5, P7). Before implementation, the developer held the plan to the features the brief asks for (D10).
- **Security posture**: grouped permissions (D05) were the developer's request.
- **Process**: one branch per task; the final plan, project setup, and common code in `chore/bootstrap`, with each Django app created in its own branch (D16); Postman updated in the same branch; evidence stored per task (P10, P12).
- **Done**: no task was ticked until its test table passed and the live run was clean.

## 3. How AI output was treated

| AI output | Check applied | Result |
|---|---|---|
| Draft plan | Developer's cross-check against the brief, then a line-by-line read | 7 gaps closed before design ([plan review](reviews/plan-review.md)) |
| Design | Traced back to the plan, then forward into tasks | Unmapped items removed |
| Application code | Test table written before the code; full suite per task | 5 issues caught by tests (1 to 5) |
| Application code | Live run against a dev server and Docker | 2 issues no unit test can show (9, 10) |
| Permission bundles | Matrix test written from the plan's endpoint table, not from the code | Item 6: code brought in line with the plan |
| Dockerfile and `.env.example` | Compose config check; parsing check; the developer's Docker run | Items 8 and 10 |
| Application code and docs | Dev testing: a module-by-module walkthrough, response types compared, every documented command run | Items 11 to 14, each fixed in its own branch with a test |
| Concurrency, recipe units, and margins | Assignment review | Items 15 to 20, each fixed in its own branch with a regression test; the concurrency tests run on PostgreSQL and fail on the previous code |
| Git operations | Staged-diff check before each commit | Commits contain only the intended paths |

The matrix test is the clearest example of the developer's approach. A test written from the code only confirms the code. Writing it from the plan's table checks the code against the intent, and it kept ADMIN out of the customer endpoints.

## 4. Accepted, refined, deferred

What happened to the AI's proposals under the developer's review:

| Outcome | Examples |
|---|---|
| **Accepted as proposed** | Single locked stock service (D06), id-ordered locking (D07), idempotency key (D08), cost snapshots and business timezone (D09), discount rules as the extra feature (D03) |
| **Refined by the developer** | `min_order_total` as a threshold (D04); grouped permission codes instead of a single admin check (D05); ADMIN bundle matched to the plan (D13) |
| **Deferred to the roadmap** | Product caching, read replicas, PgBouncer, Celery, admin 2FA, Kubernetes (D10) |
| **Kept as an open question** | Ingredient-level deduction (D02), currency and tax, discount stacking (`plan.md` section 13) |

## 5. Limits that shaped the work

- **No Docker in the AI sandbox.** Compose files were validated with `docker compose config`, and the container start path (entrypoint, gunicorn, health check) was run directly. The developer ran `docker compose up` on their own machine, which confirmed the image and settled item 10. The Docker test cases are run there.
- **SQLite in the sandbox.** The seven concurrency tests (T3-25, T3-26, T4-06, T5-23, T5-39, T6-17, T6-18) need PostgreSQL. They are skipped locally and run in Docker.

## 6. Numbers

| Measure | Value |
|---|---|
| Prompts logged | 22 |
| Decisions recorded | 17 ([decision log](decision-log.md)) |
| Planned test cases | 129 across 9 tasks |
| Automated tests in the suite | 162 (`manage.py test`: OK, 7 skipped on SQLite; all pass on PostgreSQL) |
| Postman collection | 41 requests, 74 assertions |
| Issues caught | 20, all fixed: 14 by the developer's checks (2 by live runs, 4 by dev testing), 6 by the assignment review |
| Plan gaps closed before code | 7 |

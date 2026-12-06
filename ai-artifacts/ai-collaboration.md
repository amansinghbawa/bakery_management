# How AI Was Used, Phase by Phase

Claude worked as a pair programmer. The developer set direction, asked the challenging questions, and approved every plan and merge. Claude drafted documents, code, tests, and verification scripts, and ran them. This file shows the split of work, where the human checkpoints were, and how much of the AI output survived unchanged.

## 1. Phases

| Phase | Developer | Claude | Checkpoint before moving on | Output |
|---|---|---|---|---|
| Understand the brief | Shared the assignment `.docx`; asked for a plan | Read the brief; drafted `plan.md` | Plan read against the brief line by line (P1) | `plan.md` v1 |
| Challenge the plan | Cross-checked the draft against the brief; asked for grouped permissions, scalability, and security (P2, P3) | Revised the draft; added permissions, idempotency, stock safety | Gaps listed in [`reviews/plan-review.md`](reviews/plan-review.md) | `plan.md` v2 |
| Design | Asked for the implementation design (P4) | `plan/design.md`: data model, auth, costing, discount engine, order algorithm | Each plan decision traced to a design section | `plan/design.md` |
| Improve | Asked "what else, and why" (P5) | Listed options with trade-offs | Developer picked items; the rest went to the roadmap | Decision D09 |
| Reduce | Asked to keep only what is relevant (P7) | Rewrote `requirement.md`; wrote `plan/concepts.md` | Scope held to the brief; items the brief does not ask for listed as roadmap (D10) | Smaller scope |
| Break down | Asked for tasks with subtasks and test cases (P6) | `plan/tasks/01` to `plan/tasks/09`, 111 test cases | Task order checked against dependencies | Task files |
| Build | "Implement the next task" (P8, P9, P11, P14) | Code, tests, migrations, Postman folders, one branch per task | Suite, `ruff`, migration check, live run, review checklist | 9 branches |
| Verify live | Asked to run the admin and keep Postman current (P11, P12) | newman runs, curl scripts | 0 failed assertions before a task is ticked | Logs in `test-results/` |
| Containerise | Asked for Docker with Postgres (P13) | Dockerfile, entrypoint, Compose | Compose config validated; developer's own `docker compose up` | Running stack |
| Document | Asked for README, Postman, ai-artifacts (P14) | README, these files | Fresh clone test (T9-01) | Documentation |

## 2. What the developer decided

These were not left to the AI:

- **Scope**: which improvements to build and which to defer (P5, P7). Before implementation, the developer held the plan to the features the brief asks for (D10).
- **Security posture**: grouped permissions (D05) were the developer's request.
- **Process**: one branch per task; the final plan, project setup, and common code in `chore/bootstrap`, with each Django app created in its own branch (D16); Postman updated in the same branch; logs stored per task (P12, P14).
- **Done**: no task was ticked until its test table passed and the live run was clean.

## 3. How AI output was treated

| AI output | Check applied | Result |
|---|---|---|
| First plan | Cross-check prompt, then a line-by-line read | 9 gaps fixed before design ([plan review](reviews/plan-review.md)) |
| Design | Traced back to the plan, then forward into tasks | Unmapped items removed |
| Application code | Test table written before the code; full suite per task | 6 bugs caught by tests (3 to 8) |
| Application code | Live run against a dev server | 4 bugs that unit tests passed (1, 2, 13, 14) |
| Permission bundles | Matrix test written from the plan's endpoint table, not from the code | Bug 9: code and plan disagreed |
| Dockerfile and `.env.example` | Compose config check; parsing check; real run | Bugs 11 and 14 |
| Git operations | Staged-diff check before each commit | 3 process mistakes, all undone ([bugs-caught](reviews/bugs-caught.md#process-mistakes-not-code-bugs)) |

The matrix test is the clearest example. A test written from the code would have confirmed the code. Writing it from the plan's table is what showed that ADMIN could place orders.

## 4. Accepted, changed, rejected

Of the AI proposals that reached a decision:

| Outcome | Examples |
|---|---|
| **Accepted as proposed** | Single locked stock service (D06), id-ordered locking (D07), idempotency key (D08), cost snapshots and business timezone (D09), discount rules as the extra feature (D03) |
| **Refined by the developer** | `min_order_total` as a threshold (D04); grouped permission codes instead of a single admin check (D05); ADMIN bundle matched to the plan (D13) |
| **Deferred to the roadmap** | Product caching, read replicas, PgBouncer, Celery, admin 2FA, Kubernetes (D10) |
| **Kept as an open question** | Ingredient-level deduction (D02), currency and tax, discount stacking (`plan.md` section 13) |

## 5. Limits that shaped the work

- **No Docker in the AI sandbox.** Compose files were validated with `docker compose config`, and the container start path (entrypoint, gunicorn, health check) was run directly. The first real `docker compose up` was on the developer's machine and found bug 14. T8-01 to T8-11 need Docker.
- **SQLite in the sandbox.** The two concurrency tests (T4-06, T5-23) need PostgreSQL. They are skipped locally and run in Docker.

## 6. Numbers

| Measure | Value |
|---|---|
| Prompts logged | 16 |
| Decisions recorded | 22 ([decision log](decision-log.md)) |
| Planned test cases | 147 across 9 tasks |
| Automated tests in the suite | 175 (`manage.py test`: OK, 2 skipped on SQLite) |
| Postman run | 52 requests, 93 assertions, 0 failed |
| Bugs caught and fixed | 14, of which 4 only by live runs |
| Plan gaps fixed before code | 9 |

# How AI Was Used, Phase by Phase

Claude worked as a pair programmer. The developer set direction, asked the challenging questions, and approved every plan and merge. Claude drafted documents, code, tests, and verification scripts, and ran them. This file shows the split of work and the developer's checkpoints between phases.

## 1. Phases

| Phase | Developer | Claude | Checkpoint before moving on | Output |
|---|---|---|---|---|
| Understand the brief | Shared the assignment `.docx`; asked for a plan | Read the brief; drafted `plan.md` | Plan read against the brief line by line (P1) | `plan.md` v1 |
| Challenge the plan | Cross-checked the draft against the brief; asked for grouped permissions, scalability, and security (P2, P3) | Revised the draft; added permissions, ledger, idempotency | Gaps listed in [`reviews/plan-review.md`](reviews/plan-review.md) | `plan.md` v2 |
| Design | Asked for the implementation design (P4) | `plan/design.md`: data model, auth, costing, discount engine, order algorithm | Each plan decision traced to a design section | `plan/design.md` |
| Improve | Asked "what else, and why" (P5); questioned Redis failure (P6); asked for a per-IP limit (P7) | Listed options with trade-offs | Developer picked items; the rest went to the roadmap | Decisions D09 to D13 |
| Reduce | Asked to keep only what is relevant (P9) | Rewrote `requirement.md`; wrote `plan/concepts.md` | Scope held to the brief | Smaller scope |
| Break down | Asked for tasks with subtasks and test cases (P8) | `plan/tasks/01` to `plan/tasks/09`, 147 test cases | Task order checked against dependencies | Task files |
| Build | "Implement the next task" (P10, P11, P13, P16) | Code, tests, migrations, Postman folders, one branch per task | Suite, `ruff`, migration check, live run, review checklist | 9 branches |
| Verify live | Asked to run the admin and keep Postman current (P13, P14) | newman runs, curl scripts, Mailpit API checks | 0 failed assertions before a task is ticked | Logs in `test-results/` |
| Containerise | Asked for Docker with Postgres, Redis, Mailpit (P15) | Dockerfile, entrypoint, cron, Compose | Compose config validated; developer's own `docker compose up` | Running stack |
| Document | Asked for README, Postman, ai-artifacts (P16) | README, final plan pass, these files | Fresh clone test (T9-01) | Submission |

## 2. What the developer decided

These were not left to the AI:

- **Scope**: which improvements to build and which to defer (P5, P9).
- **Risk calls**: the developer asked how login should behave if Redis fails, weighed fail-closed, fail-open, and hybrid, and chose hybrid (D10).
- **Security posture**: grouped permissions (D05) and the per-IP limit (D11) were the developer's requests.
- **Process**: one branch per task, Postman updated in the same branch, logs stored per task (P14, P16).
- **Done**: no task was ticked until its test table passed and the live run was clean.

## 3. How AI output was treated

| AI output | Check applied | Result |
|---|---|---|
| Draft plan | Developer's cross-check against the brief, then a line-by-line read | 9 gaps closed before design ([plan review](reviews/plan-review.md)) |
| Design | Traced back to the plan, then forward into tasks | Unmapped items removed |
| Application code | Test table written before the code; full suite per task | 6 issues caught by tests (3 to 8) |
| Application code | Live run against a dev server, Mailpit, and Docker | 4 issues no unit test can show (1, 2, 12, 13) |
| Permission bundles | Matrix test written from the plan's endpoint table, not from the code | Item 9: code brought in line with the plan |
| Dockerfile and `.env.example` | Compose config check; parsing check; the developer's Docker run | Items 11 and 13 |
| Dependencies | `pip-audit`, `bandit` | Runtime packages clean |
| Git operations | Staged-diff check before each commit | Commits contain only the intended paths |

The matrix test is the clearest example of the developer's approach. A test written from the code only confirms the code. Writing it from the plan's table checks the code against the intent, and it kept ADMIN out of the customer endpoints.

## 4. Accepted, refined, deferred

What happened to the AI's proposals under the developer's review:

| Outcome | Examples |
|---|---|
| **Accepted as proposed** | Counter plus ledger (D06), id-ordered locking (D07), idempotency key (D08), Redis throttles (D09), cost snapshots and business timezone (D12), Mailpit (D13), discount rules as the extra feature (D03) |
| **Refined by the developer** | `min_order_total` as a threshold (D04); grouped permission codes instead of a single admin check (D05); per-IP limit in middleware before auth (D11); hybrid login protection (D10); ADMIN bundle matched to the plan (D19) |
| **Deferred to the roadmap** | Product caching, read replicas, PgBouncer, Celery, admin 2FA, price and recipe audit history, Kubernetes |
| **Kept as an open question** | Ingredient-level deduction (D02), currency and tax, discount stacking (`plan.md` section 13) |

## 5. Limits that shaped the work

- **No Docker in the AI sandbox.** Compose files were validated with `docker compose config`, and the container start path (entrypoint, gunicorn, health check, cron) was run directly. The developer ran `docker compose up` on their own machine, which confirmed the image and settled item 13. T8-01 to T8-11 are run there.
- **SQLite in the sandbox.** The two concurrency tests (T4-06, T5-23) need PostgreSQL. They are skipped locally and run in CI and in Docker.
- **Rate limits during live runs.** Login is limited to 5 per minute per IP and the Postman collection logs in four times, so runs are spaced a minute apart.

## 6. Numbers

| Measure | Value |
|---|---|
| Prompts logged | 16 |
| Decisions recorded | 21 ([decision log](decision-log.md)) |
| Planned test cases | 147 across 9 tasks |
| Automated tests in the suite | 175 (`manage.py test`: OK, 2 skipped on SQLite) |
| Postman run | 52 requests, 93 assertions, 0 failed |
| Issues caught by the developer's checks | 13, all fixed, 4 of them by live runs |
| Plan gaps closed before code | 9 |

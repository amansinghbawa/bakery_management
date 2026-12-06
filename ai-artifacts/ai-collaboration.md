# How AI Was Used, Phase by Phase

Claude worked as a pair programmer. The developer set direction, asked the challenging questions, and approved every plan and merge. Claude drafted documents, code, tests, and verification scripts, and ran them. This file shows the split of work, where the human checkpoints were, and how much of the AI output survived unchanged.

## 1. Phases

| Phase | Developer | Claude | Checkpoint before moving on | Output |
|---|---|---|---|---|
| Understand the brief | Shared the assignment `.docx`; asked for a plan | Read the brief; drafted `plan.md` | Plan read against the brief line by line (P1) | `plan.md` v1 |
| Challenge the plan | Asked for cross-checks, grouped permissions, scalability and security (P2, P3) | Found gaps in its own draft; added permissions, ledger, idempotency | Gaps listed in [`reviews/plan-review.md`](reviews/plan-review.md) | `plan.md` v2 |
| Design | Asked for the implementation design (P4) | `plan/design.md`: data model, auth, costing, discount engine, order algorithm | Each plan decision traced to a design section | `plan/design.md` |
| Improve | Asked "what else, and why" (P5); questioned Redis failure (P6); asked for a per-IP limit (P7) | Listed options with trade-offs | Developer picked items; rejected ones went to the roadmap | Decisions D09 to D13 |
| Reduce | Asked to keep only what is relevant (P9) | Rewrote `requirement.md`; wrote `plan/concepts.md` | Over-engineered items removed | Smaller scope |
| Break down | Asked for tasks with subtasks and test cases (P8) | `plan/tasks/01` to `plan/tasks/09`, 147 test cases | Task order checked against dependencies | Task files |
| Build | "Implement the next task" (P10, P11, P13, P16) | Code, tests, migrations, Postman folders, one branch per task | Suite, `ruff`, migration check, live run, review checklist | 9 branches |
| Verify live | Asked to run the admin and keep Postman current (P13, P14) | newman runs, curl scripts, Mailpit API checks | 0 failed assertions before a task is ticked | Logs in `test-results/` |
| Containerise | Asked for Docker with Postgres, Redis, Mailpit (P15) | Dockerfile, entrypoint, cron, Compose | Compose config validated in the sandbox; first real run on the developer's Mac | Bug 14 found and fixed |
| Document | Asked for README, Postman, ai-artifacts (P16) | README, final plan pass, these files | Fresh clone test (T9-01) | Submission |

## 2. What the developer decided

These were not left to the AI:

- **Scope**: which improvements to build and which to defer (P5, P9).
- **Risk calls**: failing closed on login was questioned by the developer and replaced (D10); the `filelock` advisory was accepted only because it is dev tooling (D21).
- **Security posture**: grouped permissions (D05) and the per-IP limit (D11) were the developer's requests.
- **Process**: one branch per task, Postman updated in the same branch, logs stored per task (P14, P16).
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
| Dependencies | `pip-audit`, `bandit` | One advisory, accepted and documented |
| Git operations | Staged-diff check before each commit | 3 process mistakes, all undone ([bugs-caught](reviews/bugs-caught.md#process-mistakes-not-code-bugs)) |

The matrix test is the clearest example. A test written from the code would have confirmed the code. Writing it from the plan's table is what showed that ADMIN could place orders.

## 4. Accepted, changed, rejected

Of the AI proposals that reached a decision:

| Outcome | Examples |
|---|---|
| **Accepted as proposed** | Counter plus ledger (D06), id-ordered locking (D07), idempotency key (D08), Redis throttles (D09), cost snapshots and business timezone (D12), Mailpit (D13), discount rules as the extra feature (D03) |
| **Changed after review** | `min_order_total` from discount step to threshold (D04); `IsAdminRole` to permission codes (D05); per-IP DRF scope to middleware (D11); fail-closed throttles to hybrid (D10); ADMIN bundle trimmed (D19) |
| **Deferred to the roadmap** | Product caching, read replicas, PgBouncer, Celery, admin 2FA, price and recipe audit history, Kubernetes |
| **Kept as an open question** | Ingredient-level deduction (D02), currency and tax, discount stacking (`plan.md` section 13) |

## 5. Limits that shaped the work

- **No Docker in the AI sandbox.** Compose files were validated with `docker compose config`, and the container start path (entrypoint, gunicorn, health check, cron) was run directly. The first real `docker compose up` was on the developer's machine and found bug 14. T8-01 to T8-11 need Docker.
- **SQLite in the sandbox.** The two concurrency tests (T4-06, T5-23) need PostgreSQL. They are skipped locally and run in CI and in Docker.
- **Rate limits during live runs.** Login is limited to 5 per minute per IP and the Postman collection logs in four times, so runs are spaced a minute apart.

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

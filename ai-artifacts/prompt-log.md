# Prompt Log

One entry per significant prompt. "Verified" says how the output was checked. "Decisions" links to [`decision-log.md`](decision-log.md).

## How prompts were written

- **Ask for the plan, not the code.** Early prompts asked for plans, designs, and task tables (P1 to P9). Code was requested only once there was a task file with a test table to build against.
- **Ask why, not only what.** "What else should we consider, and why" (P5) and "Is failing closed acceptable?" (P6) produced options with trade-offs, so the choice stayed with the developer.
- **Cross-check the AI's output.** P2 had the draft plan checked against the brief before design started; the result is in [`reviews/plan-review.md`](reviews/plan-review.md).
- **Ask to remove.** P9 asked to keep only what the brief needs. Without it the plan would have kept growing.
- **Ask for evidence.** "Show test results" (P12) and "test, and store logs" (P16) meant every claim of "done" came with a log.

## Log

| # | Prompt (summary) | Output | Verified / changed | Decisions |
|---|---|---|---|---|
| 1 | Read the assignment `.docx` and create a plan as the requirement asks | First `plan.md`: scope, models, API, milestones | Read against the assignment line by line | D01, D02, D03 |
| 2 | Cross-check the plan; add scalability and security points | Pagination, throttling, idempotency, ledger, indexes, container hardening | Found and fixed a `min_order_total` field gap and an unrestricted admin | D04, D06, D07, D08 |
| 3 | Plan grouped permissions for roles | Permission codes, role bundles, `HasCodes` default deny | Endpoint-by-role table added to `plan.md` section 5 | D05 |
| 4 | Show the implementation design | `plan/design.md` (data model, auth, costing, discounts, order algorithm) | Each plan decision traced to a design section | D01 |
| 5 | What else should we consider, and why | List of improvements with reasons | Picked: Redis throttles, allowlist, cost snapshots, business timezone, key expiry, Mailpit | D09, D12, D13 |
| 6 | Is failing closed on login acceptable if Redis goes down? | Pros and cons of fail-closed, fail-open, and hybrid | Chose hybrid: local fallback limiter plus database lockout ([note](design-notes/hybrid-login-protection.md)) | D10 |
| 7 | Add a per-IP throttle | `ip` scope for every request, before auth | Enforced in middleware before auth, so invalid-token floods are counted too | D11 |
| 8 | Create tasks with subtasks and dev test cases | `plan/tasks/01` to `plan/tasks/09`, 147 test cases | Reviewed task order against dependencies | D01, D15 |
| 9 | Keep only what is relevant; explain every concept | `requirement.md` rewritten, `plan/concepts.md` | Scope held to the brief; extras moved to the roadmap | D14 |
| 10 | Start with project setup | Task 01: settings split, error shape, pagination, health | 12 tests; settings tested in subprocesses | — |
| 11 | Implement the next task | Task 02: registration, verification, JWT, lockout, throttles | 41 tests passing; staged diff checked before each commit | — |
| 12 | Show test results for tasks 1 and 2 | Ran both branches in clean worktrees | 12 and 41 tests passing | — |
| 13 | Start task 3; run the Django Admin | Admin access rule, user admin, admin lockout; server run with curl | The developer's live run settled mail-outage handling and admin lockout counting ([items](reviews/bugs-caught.md) 1 and 2) | D16, D17, D18 |
| 14 | Update `.gitignore`; keep a Postman collection while completing tasks | `.gitignore`, Postman collection, working rule in `plan/tasks/README.md` | newman: 14 requests, 25 assertions, 0 failed | D16 |
| 15 | Create Docker files; run Compose with Postgres, Redis, Mailpit | Dockerfile, entrypoint, cron, Compose, `.env.example` | Compose config validated; start path run without Docker; `.env.example` parsing checked (item 11) | — |
| 16 | Implement pending tasks one by one, test, and store logs | Tasks 03, 04, 05, 06, 07, 09 and the Docker follow-ups | Per task: suite log, Postman or smoke log; items 3 to 12 settled by the checks; the developer's Docker run confirmed the image (item 13) | D19, D20, D21 |

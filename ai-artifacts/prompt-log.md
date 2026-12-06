# Prompt Log

One entry per significant prompt. "Verified" says how the output was checked. "Decisions" links to [`decision-log.md`](decision-log.md).

## How prompts were written

- **Ask for the plan, not the code.** Early prompts asked for plans, designs, and task tables (P1 to P9). Code was requested only once there was a task file with a test table to build against.
- **Ask why, not only what.** "What else should we consider, and why" (P5) and "Is failing closed acceptable?" (P6) produced options with trade-offs, so the choice stayed with the developer.
- **Ask for a cross-check of the AI's own output.** P2 asked Claude to check its first plan against the brief; it found the gaps in [`reviews/plan-review.md`](reviews/plan-review.md).
- **Ask to remove.** P9 asked to keep only what the brief needs. Without it the plan would have kept growing.
- **Ask for evidence.** "Show test results" (P12) and "test, and store logs" (P16) meant every claim of "done" came with a log.

## Log

| # | Prompt (summary) | Output | Verified / changed | Decisions |
|---|---|---|---|---|
| 1 | Read the assignment `.docx` and create a plan as the requirement asks | First `plan.md`: scope, models, API, milestones | Read against the assignment line by line | D01, D02, D03 |
| 2 | Cross-check the plan; add scalability and security points | Pagination, idempotency, stock safety, indexes, container hardening | Found and fixed a `min_order_total` field gap and an unrestricted admin | D04, D06, D07, D08 |
| 3 | Plan grouped permissions for roles | Permission codes, role bundles, `HasCodes` default deny | Endpoint-by-role table added to `plan.md` section 5 | D05 |
| 4 | Show the implementation design | `plan/design.md` (data model, auth, costing, discounts, order algorithm) | Each plan decision traced to a design section | D01 |
| 5 | What else should we consider, and why | List of improvements with reasons | Picked: cost snapshots, business timezone, key expiry | D09 |
| 6 | Create tasks with subtasks and dev test cases | `plan/tasks/01` to `plan/tasks/09`, 111 test cases | Reviewed task order against dependencies | D01, D11, D16 |
| 7 | Keep only what is relevant; explain every concept | `requirement.md` rewritten, `plan/concepts.md` | Scope held to the brief | D10 |
| 8 | Start with project setup | Task 01: settings split, error shape, pagination, health | 10 tests; settings tested in subprocesses | — |
| 9 | Implement the next task | Task 02: registration, JWT, permission codes | 22 tests passing; staged diff checked before each commit | — |
| 10 | Show test results for tasks 1 and 2 | Ran both branches in clean worktrees | 10 and 22 tests passing | — |
| 11 | Start task 3; run the Django Admin | Admin access rule, user admin; server run with curl | The developer's live run of the admin with curl | D12 |
| 12 | Update `.gitignore`; keep a Postman collection while completing tasks | `.gitignore`, Postman collection, working rule in `plan/tasks/README.md` | newman run of the auth folder: 0 failed assertions | D12 |
| 13 | Create Docker files; run Compose with Postgres | Dockerfile, entrypoint, Compose, `.env.example` | Compose config validated; start path run without Docker; `.env.example` parsing checked (item 8) | — |
| 14 | Implement pending tasks one by one, test, and store logs | Tasks 03, 04, 05, 06, 07, 09 and the Docker follow-ups | Per task: suite log, Postman or smoke log; items 1 to 9 settled by the checks; the developer's Docker run confirmed the image (item 10) | D13, D14, D15 |

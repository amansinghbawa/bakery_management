# Prompt Log

One entry per significant prompt. "Verified" says how the output was checked.

| # | Prompt (summary) | Output | Verified / changed |
|---|---|---|---|
| 1 | Read the assignment `.docx` and create a plan as the requirement asks | First `plan.md`: scope, models, API, milestones | Read against the assignment line by line |
| 2 | Cross-check the plan; add scalability and security points | Pagination, throttling, idempotency, ledger, indexes, container hardening | Found and fixed a `min_order_total` field gap and an unrestricted admin |
| 3 | Plan grouped permissions for roles | Permission codes, role bundles, `HasCodes` default deny | Endpoint-by-role table added to `plan.md` section 5 |
| 4 | Show the implementation design | `plan/design.md` (data model, auth, costing, discounts, order algorithm) | Each plan decision traced to a design section |
| 5 | What else should we consider, and why | List of improvements with reasons | Picked: Redis throttles, allowlist, cost snapshots, business timezone, key expiry, Mailpit |
| 6 | Is failing closed on login acceptable if Redis goes down? | Pros and cons of fail-closed, fail-open, and hybrid | Chose hybrid: local fallback limiter plus database lockout ([note](design-notes/hybrid-login-protection.md)) |
| 7 | Add a per-IP throttle | `ip` scope for every request, before auth | Later moved to middleware so invalid-token floods count too |
| 8 | Create tasks with subtasks and dev test cases | `plan/tasks/01` to `plan/tasks/09`, 147 test cases | Reviewed task order against dependencies |
| 9 | Keep only what is relevant; explain every concept | `requirement.md` rewritten, `plan/concepts.md` | Removed over-engineered items |
| 10 | Start with project setup | Task 01: settings split, error shape, pagination, health | 12 tests; settings tested in subprocesses |
| 11 | Implement the next task | Task 02: registration, verification, JWT, lockout, throttles | 41 tests; a broken commit split was undone and redone |
| 12 | Show test results for tasks 1 and 2 | Ran both branches in clean worktrees | 12 and 41 tests passing |
| 13 | Start task 3; run the Django Admin | Admin access rule, user admin, admin lockout; server run with curl | Live run found a 500 on mail outage and a customer self-lockout ([bugs](reviews/bugs-caught.md) 1 and 2) |
| 14 | Update `.gitignore`; keep a Postman collection while completing tasks | `.gitignore`, Postman collection, working rule in `plan/tasks/README.md` | newman: 14 requests, 25 assertions, 0 failed |
| 15 | Create Docker files; run Compose with Postgres, Redis, Mailpit | Dockerfile, entrypoint, cron, Compose, `.env.example` | Compose config validated; start path run without Docker; found inline `.env` comment bug |
| 16 | Implement pending tasks one by one, test, and store logs | Tasks 03, 04, 05, 06, 07, 09 and the Docker follow-ups | Per task: suite log, Postman or smoke log; bugs 3 to 13 caught on the way |

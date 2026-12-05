# AI Artifacts

How AI (Claude) was used to build this project, and how its output was checked.

| File | What it holds |
|---|---|
| [`prompt-log.md`](prompt-log.md) | One entry per significant prompt: what was asked, what came back, what was verified or changed |
| [`design-notes/`](design-notes/) | The decisions that took real discussion, with the options and the reason for the choice |
| [`reviews/bugs-caught.md`](reviews/bugs-caught.md) | Every bug found by tests or live runs, who introduced it, and how it was caught |
| [`demo-script.md`](demo-script.md) | Walkthrough for the follow-up session |

## Working method

1. **Plan before code.** The assignment document was turned into `plan.md`, then `plan/design.md`, then `plan/tasks/` with test case tables. Code started only after the plan was reviewed.
2. **One task, one branch.** Each task was implemented on its own branch with subtask-sized commits.
3. **Tests first-class.** Every task has a test table (T<task>-<nn>). Each task ends with the full suite, `ruff`, and the migration check passing.
4. **Live verification.** Unit tests are not the end. Each task was also run against a live dev server: the Postman collection with newman, and curl scripts for the Django Admin.
5. **Distrust the output.** AI-written code was treated as a draft. The bugs it introduced, and the tests that caught them, are listed in `reviews/bugs-caught.md`.

## Limits of this environment

Docker was not available in the AI sandbox. Compose files were validated with the Compose CLI, and the container start path was run directly (entrypoint, gunicorn, health check, cron). The Docker test cases (T8-01 to T8-11) and the two PostgreSQL-only concurrency tests still need a run on a machine with Docker; CI runs the PostgreSQL tests.

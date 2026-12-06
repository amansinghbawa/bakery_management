# 09. Documentation and Submission

**Goal:** a repository a reviewer can clone, run, test, and understand. Documentation, the Postman collection, AI artifacts, and git history all match the code.

**Depends on:** all tasks
**Branch:** `docs/readme-postman`

## Subtasks

- [ ] 9.1 `README.md`: local setup, Docker setup, environment variables, API examples for each role, test commands, and a "How AI was used" section linking to `ai-artifacts/`.
- [ ] 9.2 Finalise `postman/bakery.postman_collection.json`. Tasks 02 to 07 each add their folder as they land (auth, products, inventory, orders, admin, error cases). Check folder order, descriptions, and that a full run passes.
- [ ] 9.3 Optional: OpenAPI schema at `/api/schema/` (drf-spectacular). Not built: the README API table and the Postman collection cover every endpoint.
- [ ] 9.4 `ai-artifacts/`: `README.md`, `prompt-log.md` with one entry per significant prompt, `design-notes/`, and `reviews/`.
- [ ] 9.5 Check `plan.md` against the code: decisions match, and the traceability table is accurate.
- [ ] 9.6 Git: one branch per task, incremental commits, no secrets or IDE files. Tag the submission commit.
- [ ] 9.7 Demo script for the follow-up: architecture walkthrough, live test run, one AI-caused bug and how a test caught it, stock-locking code walkthrough.

## Acceptance

- A fresh clone follows the README exactly and reaches a passing test run.
- The Postman collection runs end to end with no failed assertions.
- Every requirement in the traceability table maps to working code.

## Test cases

| ID | Layer | Case | Expected |
|---|---|---|---|
| T9-01 | manual | Fresh clone, follow README local steps | App runs; tests pass |
| T9-02 | manual | Fresh clone, follow README Docker steps | App runs; tests pass in container |
| T9-03 | manual | Postman Collection Runner, all folders | 0 failed assertions |
| T9-04 | manual | Every endpoint in `design.md` section 7 | Present in Postman or README |
| T9-05 | manual | `git log --all --stat` | No `.env`, `.idea`, or `*.docx`; one or more commits per task branch |
| T9-06 | manual | `ai-artifacts/prompt-log.md` | At least one entry per task |
| T9-07 | manual | `plan.md` traceability table walked line by line | Each row points to working code and a passing test |

## Review checklist

- [ ] README commands are copy-paste runnable.
- [ ] Postman variables contain no real secrets.
- [ ] Submission commit is tagged, and the tagged commit passes the test suite.

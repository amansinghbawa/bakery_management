# Branching and delivery

## Branches

One branch per task, stacked in dependency order. Each branch starts from the one before it, so the last holds the whole project, and `dev` merges them all.

```
main
 └─ chore/bootstrap          01 project setup
     └─ feature/accounts     02 auth, throttles, lockout
         └─ feature/catalog  03 ingredients, items, recipes, costing
             └─ feature/inventory   04 ledger and stock service
                 └─ feature/orders  05 discounts, orders, bills
                     └─ feature/django-admin   06 admin site
                         └─ test/suite-hardening   07 route check, matrix, logs, CI
                             └─ chore/docker   08 image, Compose, cron
                                 └─ docs/readme-postman   09 README, Postman, ai-artifacts
```

| Option | For | Against |
|---|---|---|
| One branch for everything | Simple | No reviewable units; history shows no progression |
| Parallel feature branches off `main` | Independent merges | Orders need catalog and inventory; constant merge conflicts in settings and URLs |
| **Stacked branches (chosen)** | Each branch reviewable as a diff against its parent; dependencies explicit | A fix in an early branch has to be carried up the stack |

**Carrying fixes up.** Fixes found late were committed on the branch where the code lives (for example the dev server log redaction on `test/suite-hardening`) and the branches above it were rebased. One restack picked the wrong fork point; it was aborted and redone (process mistake 3 in `reviews/bugs-caught.md`).

**Folded branches.** Four planned branches were folded into others because they were too small or had no caller on their own: `feature/discounts` into `feature/orders`, `feature/pagination-and-healthz` into tasks 01 to 06, `chore/security-scan` into `test/suite-hardening`, `docs/plan` into `docs/readme-postman`.

## Commits

- Imperative, scoped messages (`feat(orders): ...`, `fix(admin): ...`, `docs(tasks): ...`).
- One subtask per commit. From task 02 on, each task branch opens with its task breakdown commit and ends with a "tick task" commit.
- Fixes carry the cause in the body (for example `141b757`, `8f42037`, `99daa7d`), so the history explains itself.
- Before each commit, the staged diff is checked against the intended paths. This rule came from process mistake 1.

## Definition of done per task

1. Every subtask checked in `plan/tasks/<nn>-*.md`.
2. The task's test table passes: `scripts/test_report.sh <name>` runs the suite, `ruff`, and the migration check, and stores the log.
3. Live run: Postman folders for the task with newman, or curl scripts for the Django Admin.
4. The global review checklist in `plan/tasks/README.md`.
5. Postman collection updated in the same branch as the endpoints.

**How this was decided.** Claude proposed the branch chain in the plan; the developer asked for one branch per task with subtask commits (P8), the Postman rule (P14), and stored logs per task (P16).

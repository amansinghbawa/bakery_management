# Plan Review

Claude wrote the first draft of `plan.md` from the assignment. Before any design or code, the draft was cross-checked (P2), extended with grouped permissions (P3), and revised again after the improvement round (P5 to P7). This file lists what those reviews found. All of it was fixed in prose, before a line of code existed.

The P2 fixes were made before the first commit, so `4f07aa8` already contains them; `plan.md` section 11 ("Corrections made in earlier revisions") records them. The P3 and P5 to P7 changes are in `4357d35` and `f740953`.

## Gaps found in the first plan

| # | Gap in the first draft | Risk if built as written | Found by | Now |
|---|---|---|---|---|
| 1 | `min_order_total` described as an order-level discount step, with no model field to store it | Engine and model disagree; the rule could not be configured | P2 cross-check | A threshold on the rule (D04) |
| 2 | Django Admin open to any staff user | A staff customer could edit prices and stock | P2 cross-check | `is_staff` and `role == ADMIN` required |
| 3 | Registration could accept a `role` field | Self-registration as ADMIN | P2 cross-check | Role ignored on register and on `PATCH /auth/me/` (T2-20) |
| 4 | One `IsAdminRole` check | No room for a service account; every new role means editing views | P3 (`4357d35`) | Permission codes in role bundles (D05) |
| 5 | No pagination | Unbounded list responses | P2 cross-check | Every list paginated; checked in the review checklist |
| 6 | No idempotency on order placement | A retried request places two orders and deducts stock twice | P2 cross-check | `Idempotency-Key` (D08) |
| 7 | Stock as a bare counter | No audit trail; no way to prove the counter is right | P2 cross-check | Counter plus ledger (D06) |
| 8 | No indexes listed | Order history and active-rule lookups scan | P2 cross-check | Six indexes in `plan.md` section 3 |
| 9 | DRF `anon` and `user` throttles with the default cache | Limits per container; invalid-token floods not counted | P6, P7 (`f740953`) | Redis counters, per-IP middleware, hybrid fallback (D09 to D11) |

## Questions the review raised and how they were settled

| Question | Settled by |
|---|---|
| What does an order deduct from? | Assumption stated (finished items) and listed as open question 1 (D02) |
| What happens to old bills when prices change? | Price and cost snapshots on `OrderLine` (D12) |
| When does a promotion end for a customer in another timezone? | Business timezone for discount dates (D12) |
| What if Redis is down during a login attack? | Hybrid protection (D10) |
| Can an allowlisted internal IP read data? | No: the allowlist skips throttles only; data needs a `SERVICE` JWT |
| Is everything in the plan needed for the brief? | Roadmap section for deferred items (D14) |

## What the review did not catch

Caught later, in code or live runs, and listed in [`bugs-caught.md`](bugs-caught.md):

- The plan's endpoint table said admins cannot place orders, but the first permission bundle gave them the code (bug 9). The plan was right; the code drifted. A test written from the plan caught it.
- Token values in URLs reaching logs (bugs 10 and 13). The plan said "no secrets in logs" but did not list the access log or the dev server log as places to check.
- Email delivery as a point of failure (bug 1). The plan treated email as fire-and-forget without saying what happens when SMTP is down.

**Lesson.** A plan review finds missing features and wrong rules. It does not find leaks between components (logs, mail, file modes). Those were found by running the system.

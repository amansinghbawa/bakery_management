# Permission codes

Views declare the codes each action needs (`required_codes`); roles map to code bundles (`accounts/permissions.py`). An action with no declaration is denied.

- CUSTOMER: view products, place orders, view own orders, view own profile. Unverified customers hold only the profile code and get 403 `email_not_verified` elsewhere.
- ADMIN: everything except the customer-facing codes (`products.view_active`, `orders.place`, `orders.view_own`). Admins work through the admin endpoints. This was changed during task 07 to match the endpoint table in `plan.md` section 5.
- SERVICE: view products, view the inventory summary, view sales reports. For internal services with their own JWT.

`common/routes.py` walks the URL conf and fails the build if any action lacks a declaration (T7-01). The permission matrix (T7-02) checks 13 endpoints against five roles.

## Why codes, not role checks or Django groups

| Option | For | Against |
|---|---|---|
| `role == ADMIN` checks (first plan's `IsAdminRole`) | Smallest | Every new role means editing every view; no room for a service account |
| Django groups and model permissions | Built in | Per-model add, change, delete does not match actions such as "place order" or "view own orders"; stored in the database, so environments can drift |
| **Codes declared in code, bundled per role (chosen)** | Actions named in business terms; all bundles reviewed in one file; testable as data | One small custom permission class (`HasCodes`) |

## History

1. **Plan (P3).** The developer asked for grouped permissions. `IsAdminRole` was replaced by codes and bundles, and `plan.md` section 5 gained an endpoint-by-role table with the expected 401, 403, and 404 for each.
2. **Task 02.** The `SERVICE` role was added for internal services, so an allowlisted IP never means data access on its own.
3. **Task 07.** The permission matrix test was written from the plan's table, not from the code. It failed: ADMIN held the customer codes and got 200 on `/products/` and `/orders/`. The plan was the intended behaviour, so the code changed (bug 9, decision D19).

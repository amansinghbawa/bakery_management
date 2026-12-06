# Permission codes

Views declare the codes each action needs (`required_codes`); roles map to code bundles (`accounts/permissions.py`). An action with no declaration is denied.

- CUSTOMER: view products, place orders, view own orders, view own profile.
- ADMIN: everything except the customer-facing codes (`products.view_active`, `orders.place`, `orders.view_own`). Admins work through the admin endpoints. This matches the endpoint table in `plan.md` section 5 and is enforced by the permission matrix test.

`common/routes.py` walks the URL conf and fails the build if any action lacks a declaration (T7-01). The permission matrix (T7-02) checks 13 endpoints against three roles: anonymous, customer, and admin.

## Why codes, not role checks or Django groups

| Option | For | Against |
|---|---|---|
| `role == ADMIN` checks (`IsAdminRole`) | Smallest | Rules are spread across views; nothing names what each role may do |
| Django groups and model permissions | Built in | Per-model add, change, delete does not match actions such as "place order" or "view own orders"; stored in the database, so environments can drift |
| **Codes declared in code, bundled per role (chosen)** | Actions named in business terms; all bundles reviewed in one file; testable as data | One small custom permission class (`HasCodes`) |

## History

1. **Plan (P3).** The developer asked for grouped permissions: codes and bundles instead of a single admin check, and `plan.md` section 5 gained an endpoint-by-role table with the expected 401, 403, and 404 for each.
2. **Task 07.** The permission matrix test was written from the plan's table, not from the code, so every role is held to the intended behaviour. It kept ADMIN out of the customer endpoints (`/products/`, `/orders/`), as the plan specifies (item 8, decision D17).

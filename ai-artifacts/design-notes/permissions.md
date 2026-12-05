# Permission codes

Views declare the codes each action needs (`required_codes`); roles map to code bundles (`accounts/permissions.py`). An action with no declaration is denied.

- CUSTOMER: view products, place orders, view own orders, view own profile. Unverified customers hold only the profile code and get 403 `email_not_verified` elsewhere.
- ADMIN: everything except the customer-facing codes (`products.view_active`, `orders.place`, `orders.view_own`). Admins work through the admin endpoints. This was changed during task 07 to match the endpoint table in `plan.md` section 5.
- SERVICE: view products, view the inventory summary, view sales reports. For internal services with their own JWT.

`common/routes.py` walks the URL conf and fails the build if any action lacks a declaration (T7-01). The permission matrix (T7-02) checks 13 endpoints against five roles.

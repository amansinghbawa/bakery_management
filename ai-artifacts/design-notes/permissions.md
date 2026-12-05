# Permission codes

Views declare the codes each action needs (`required_codes`); roles map to code bundles (`accounts/permissions.py`). An action with no declaration is denied.

- CUSTOMER: view products, place orders, view own orders, view own profile. 
- ADMIN: everything except the customer-facing codes (`products.view_active`, `orders.place`, `orders.view_own`). Admins work through the admin endpoints. This was changed during task 07 to match the endpoint table in `plan.md` section 5.

`common/routes.py` walks the URL conf and fails the build if any action lacks a declaration (T7-01). The permission matrix (T7-02) checks 13 endpoints against five roles.

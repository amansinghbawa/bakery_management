# 06. Admin Customisation

**Goal:** Django Admin for master data and configuration. Access is limited to ADMIN staff, and records that must not change are read-only.

**Depends on:** 02, and each model from 03, 04, and 05 as it lands
**Branch:** `feature/django-admin`

## Subtasks

- [x] 6.1 Admin URL path from `DJANGO_ADMIN_PATH`. Production does not serve `/admin/` by default.
- [x] 6.2 Access rule: `is_staff` and `has_codes(user, [ADMIN_SITE_ACCESS])`. Customers and staff without the ADMIN role are refused.
- [x] 6.3 User admin: `role` editable by superusers only. `email_verified` and lock fields are read-only. Add an "Unlock account" action.
- [ ] 6.4 Ingredient admin: list, search by name, filter by `is_active`.
- [ ] 6.5 BakeryItem admin with an inline `RecipeLine` formset that uses the shared percentage validator. `stock_quantity` is read-only. Add a "Restock" action that calls `adjust_stock` (task 04).
- [ ] 6.6 DiscountRule admin: list shows active window and priority. Reject `valid_until` before `valid_from`.
- [ ] 6.7 InventoryMovement, Order, and OrderLine admin: read-only. No add, change, or delete.
- [x] 6.8 Admin login uses the same lockout as the API. Wrap the Django admin login form so failures call `record_failure`.
- [ ] 6.9 Cost fields are visible to admins in the Order admin, with margin per line.

## Acceptance

- A staff admin can create a bakery item with a recipe in the admin, and invalid recipes show form errors.
- A customer account cannot log in to `/admin/`.
- Read-only models reject add, change, and delete.

## Test cases

| ID | Layer | Case | Expected |
|---|---|---|---|
| T6-01 | api | Customer with valid credentials opens `/admin/` | Refused (redirect to login or 403) |
| T6-02 | api | Staff user without ADMIN role opens `/admin/` | Refused |
| T6-03 | api | ADMIN staff opens the changelist of each registered model | 200 |
| T6-04 | api | Non-superuser staff edits a user | `role` field absent or disabled |
| T6-05 | service | Recipe inline totalling 99.99 | Form error |
| T6-06 | service | Recipe inline with a duplicate ingredient | Form error |
| T6-07 | service | "Restock" action with quantity 10 | Stock +10; one `RESTOCK` movement with actor |
| T6-08 | api | Add, change, and delete on `InventoryMovement` | Not permitted |
| T6-09 | api | Order admin change view | Read-only; cost and margin fields visible |
| T6-10 | service | DiscountRule with `valid_until` before `valid_from` | Form error |
| T6-11 | service | Repeated wrong passwords on `/admin/login/` | Lock applied (same as API) |
| T6-12 | unit | Prod settings with default admin path | Not the default path |
| T6-13 | service | "Unlock account" on a locked user | `locked_until` cleared |
| T6-14 | service | Customer enters the correct password at `/admin/login/` five times | No failure counted; account not locked |

## Notes

- Done now: 6.1, 6.2, 6.3, 6.8. Tests T6-01 to T6-04, T6-11 to T6-14 pass (`accounts/tests/test_admin.py`).
- Blocked until the models land: 6.4 (Ingredient, task 03), 6.5 (BakeryItem and RecipeLine, task 03, plus `adjust_stock` from task 04), 6.6 (DiscountRule, task 05), 6.7 (InventoryMovement, Order, OrderLine, tasks 04 and 05), 6.9 (Order cost and margin, task 05). Their tests T6-05 to T6-10 wait too.
- Admin access needs both `is_staff` and the ADMIN_SITE_ACCESS code. Django's own model permissions still apply on top, so a non-superuser staff member needs `view_user` or `change_user` to open the user list.
- The admin add form asks for `email`. Without it, blank emails would collide on the unique field.
- Production serves the admin at `staff-console/` by default (`DJANGO_ADMIN_PATH` overrides it).

## Review checklist

- [ ] Admin access requires both `is_staff` and the admin code.
- [ ] No admin path allows changing stock without a ledger row.
- [ ] Read-only models have add, change, and delete disabled, not just hidden.

"""Permission codes, role bundles, and the default-deny HasCodes class (design.md section 6).

Python 3.10 has no StrEnum, so codes use (str, Enum).
"""

from enum import Enum

from rest_framework.permissions import BasePermission


class Code(str, Enum):
    PRODUCTS_VIEW_ACTIVE = "products.view_active"
    CATALOG_MANAGE = "catalog.manage"
    INVENTORY_VIEW = "inventory.view"
    INVENTORY_ADJUST = "inventory.adjust"
    INVENTORY_VIEW_LEDGER = "inventory.view_ledger"
    DISCOUNTS_MANAGE = "discounts.manage"
    ORDERS_PLACE = "orders.place"
    ORDERS_VIEW_OWN = "orders.view_own"
    ORDERS_VIEW_ALL = "orders.view_all"
    USERS_VIEW_SELF = "users.view_self"
    USERS_MANAGE = "users.manage"
    REPORTS_VIEW_SALES = "reports.view_sales"
    ADMIN_SITE_ACCESS = "admin_site.access"


ALL_CODES = frozenset(Code)

CUSTOMER_CODES = frozenset(
    {Code.PRODUCTS_VIEW_ACTIVE, Code.ORDERS_PLACE, Code.ORDERS_VIEW_OWN, Code.USERS_VIEW_SELF}
)
SERVICE_CODES = frozenset({Code.PRODUCTS_VIEW_ACTIVE, Code.INVENTORY_VIEW, Code.REPORTS_VIEW_SALES})

# Admins manage the shop through the admin endpoints. The customer-facing codes are left out,
# so admins get 403 on /products/ and /orders/ (plan.md section 5 endpoint table).
ADMIN_CODES = ALL_CODES - {Code.PRODUCTS_VIEW_ACTIVE, Code.ORDERS_PLACE, Code.ORDERS_VIEW_OWN}

ROLE_BUNDLES = {
    "ADMIN": ADMIN_CODES,
    "CUSTOMER": CUSTOMER_CODES,
    "SERVICE": SERVICE_CODES,
}

# Customers who have not verified their email: profile only.
UNVERIFIED_BUNDLE = frozenset({Code.USERS_VIEW_SELF})

EMAIL_NOT_VERIFIED = "email_not_verified"


def is_unverified_customer(user) -> bool:
    return user.role == "CUSTOMER" and not user.email_verified


def effective_bundle(user):
    if is_unverified_customer(user):
        return UNVERIFIED_BUNDLE
    return ROLE_BUNDLES.get(user.role, frozenset())


def has_codes(user, codes) -> bool:
    if user is None or not user.is_authenticated:
        return False
    return set(codes) <= effective_bundle(user)


class HasCodes(BasePermission):
    """The view declares `required_codes`: action name -> codes. Undeclared actions are denied."""

    def has_permission(self, request, view):
        action = getattr(view, "action", None) or request.method.lower()
        required = getattr(view, "required_codes", {}).get(action)
        if required is None:
            return False  # default deny
        if has_codes(request.user, required):
            return True
        if request.user.is_authenticated and is_unverified_customer(request.user):
            if set(required) <= CUSTOMER_CODES:
                self.message = "Verify your email address to use this feature."
                self.code = EMAIL_NOT_VERIFIED
        return False

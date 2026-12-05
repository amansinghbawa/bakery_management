"""The Bakery admin site. Access needs is_staff and the ADMIN_SITE_ACCESS code (design.md 13)."""

from django.contrib import admin

from accounts.forms import LockoutAuthenticationForm
from accounts.permissions import Code, has_codes


class BakeryAdminSite(admin.AdminSite):
    site_header = "Bakery administration"
    login_form = LockoutAuthenticationForm

    def has_permission(self, request):
        user = request.user
        return user.is_active and user.is_staff and has_codes(user, [Code.ADMIN_SITE_ACCESS])

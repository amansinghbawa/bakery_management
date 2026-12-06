from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import UserCreationForm

from accounts.models import User

LOCK_FIELDS = ("email_verified", "failed_login_count", "failed_login_at", "locked_until")


class BakeryUserCreationForm(UserCreationForm):
    # Email is required and unique, so the add form must ask for it.
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email")


@admin.register(User)
class BakeryUserAdmin(UserAdmin):
    add_form = BakeryUserCreationForm
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("username", "email", "password1", "password2")}),
    )
    fieldsets = UserAdmin.fieldsets + (("Bakery", {"fields": ("role", *LOCK_FIELDS)}),)
    list_display = ("username", "email", "role", "is_staff", "email_verified")
    actions = ["unlock_accounts"]

    def get_readonly_fields(self, request, obj=None):
        readonly = list(super().get_readonly_fields(request, obj)) + list(LOCK_FIELDS)
        if not request.user.is_superuser:
            readonly.append("role")  # only superusers change roles
        return readonly

    @admin.action(description="Unlock selected accounts")
    def unlock_accounts(self, request, queryset):
        count = queryset.update(locked_until=None, failed_login_count=0, failed_login_at=None)
        self.message_user(request, f"Unlocked {count} account(s).")

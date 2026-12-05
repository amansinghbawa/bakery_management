from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import UserCreationForm

from accounts.models import User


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
    fieldsets = UserAdmin.fieldsets + (("Bakery", {"fields": ("role",)}),)
    list_display = ("username", "email", "role", "is_staff")

    def get_readonly_fields(self, request, obj=None):
        readonly = list(super().get_readonly_fields(request, obj))
        if not request.user.is_superuser:
            readonly.append("role")  # only superusers change roles
        return readonly

"""Admin login form with the same account lockout as the API (design.md 5.4, task 06.8)."""

from django import forms
from django.contrib.admin.forms import AdminAuthenticationForm

from accounts.lockout import is_locked, record_failure, record_success
from accounts.models import User


class LockoutAuthenticationForm(AdminAuthenticationForm):
    def clean(self):
        username = self.data.get("username", "")
        user = User.objects.filter(username=username).first() if username else None
        if user is not None and is_locked(user):
            raise forms.ValidationError(
                self.error_messages["invalid_login"],
                code="invalid_login",
                params={"username": self.username_field.verbose_name},
            )
        try:
            cleaned = super().clean()
        except forms.ValidationError:
            # user_cache is set when the password was right but the account is not
            # allowed in (not staff, inactive). Only a wrong password counts as a failure.
            if user is not None and self.user_cache is None:
                record_failure(user.pk)
            raise
        if user is not None:
            record_success(user.pk)
        return cleaned

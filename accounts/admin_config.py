"""Admin AppConfig. Kept out of apps.py so Django does not use it as the `accounts` config."""

from django.contrib.admin.apps import AdminConfig


class BakeryAdminConfig(AdminConfig):
    default_site = "accounts.admin_site.BakeryAdminSite"

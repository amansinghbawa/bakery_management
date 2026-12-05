"""Task 06 tests that need only the User model: T6-01 to T6-04 and T6-12."""

import importlib.util
import os
from pathlib import Path
from unittest import mock

from django.contrib.auth.models import Permission
from django.test import TestCase

from accounts.models import User

PASSWORD = "correct-horse-battery-42"
ADMIN_INDEX = "/admin/"
USER_CHANGELIST = "/admin/accounts/user/"


class AdminAccessTests(TestCase):
    def make_user(self, username, role="CUSTOMER", is_staff=False, is_superuser=False):
        user = User.objects.create_user(
            username=username,
            email=f"{username}@example.com",
            password=PASSWORD,
            role=role,
            is_staff=is_staff,
            is_superuser=is_superuser,
        )
        return user

    def test_customer_is_refused_at_admin(self):  # T6-01
        self.client.force_login(self.make_user("cust"))
        response = self.client.get(ADMIN_INDEX)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login/", response["Location"])

    def test_staff_without_admin_role_is_refused(self):  # T6-02
        staff = self.make_user("clerk", role="CUSTOMER", is_staff=True)
        staff.user_permissions.add(*Permission.objects.filter(codename__endswith="_user"))
        self.client.force_login(staff)
        response = self.client.get(USER_CHANGELIST)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login/", response["Location"])

    def test_admin_staff_opens_changelist(self):  # T6-03
        admin_user = self.make_user("boss", role="ADMIN", is_staff=True, is_superuser=True)
        self.client.force_login(admin_user)
        self.assertEqual(self.client.get(ADMIN_INDEX).status_code, 200)
        self.assertEqual(self.client.get(USER_CHANGELIST).status_code, 200)

    def test_non_superuser_admin_cannot_see_role_field(self):  # T6-04
        staff = self.make_user("clerk", role="ADMIN", is_staff=True)
        staff.user_permissions.add(*Permission.objects.filter(codename__endswith="_user"))
        target = self.make_user("target")
        self.client.force_login(staff)
        response = self.client.get(f"/admin/accounts/user/{target.pk}/change/")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("role", response.context["adminform"].form.fields)


class ProdAdminPathTests(TestCase):
    def test_prod_admin_path_is_not_the_default(self):  # T6-12
        prod_file = Path(__file__).resolve().parents[2] / "config" / "settings" / "prod.py"
        env = {
            "DJANGO_SECRET_KEY": "x" * 50,
            "DJANGO_ALLOWED_HOSTS": "example.com",
            "DATABASE_URL": "sqlite:////tmp/prod-check.sqlite3",
        }
        with mock.patch.dict(os.environ, env, clear=False):
            spec = importlib.util.spec_from_file_location("prod_check", prod_file)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
        self.assertNotEqual(module.ADMIN_PATH, "admin/")

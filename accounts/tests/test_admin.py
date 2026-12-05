"""Task 06 tests that need only the User model: T6-01 to T6-04 and T6-11 to T6-13."""

import importlib.util
import os
from datetime import timedelta
from pathlib import Path
from unittest import mock

from django.contrib.auth.models import Permission
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from accounts.models import User

PASSWORD = "correct-horse-battery-42"
ADMIN_INDEX = "/admin/"
USER_CHANGELIST = "/admin/accounts/user/"


class AdminAccessTests(TestCase):
    def setUp(self):
        cache.clear()

    def make_user(self, username, role="CUSTOMER", is_staff=False, is_superuser=False):
        user = User.objects.create_user(
            username=username,
            email=f"{username}@example.com",
            password=PASSWORD,
            email_verified=True,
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
        staff = self.make_user("svc", role="SERVICE", is_staff=True)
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

    def test_unlock_action_clears_lock(self):  # T6-13
        boss = self.make_user("boss2", role="ADMIN", is_staff=True, is_superuser=True)
        locked = self.make_user("locked")
        locked.locked_until = timezone.now() + timedelta(minutes=10)
        locked.failed_login_count = 5
        locked.save()
        self.client.force_login(boss)
        response = self.client.post(
            USER_CHANGELIST,
            {"action": "unlock_accounts", "_selected_action": [locked.pk]},
        )
        self.assertEqual(response.status_code, 302)
        locked.refresh_from_db()
        self.assertIsNone(locked.locked_until)
        self.assertEqual(locked.failed_login_count, 0)


class AdminLoginLockoutTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_repeated_wrong_admin_passwords_lock_the_account(self):  # T6-11
        User.objects.create_user(
            username="boss3",
            email="boss3@example.com",
            password=PASSWORD,
            role="ADMIN",
            is_staff=True,
            is_superuser=True,
            email_verified=True,
        )
        for _ in range(5):
            self.client.post("/admin/login/", {"username": "boss3", "password": "wrong-password"})
        user = User.objects.get(username="boss3")
        self.assertIsNotNone(user.locked_until)
        # The API uses the same lock, so the correct password is refused there too.
        response = self.client.post(
            "/api/v1/auth/token/", {"username": "boss3", "password": PASSWORD}, format="json"
        )
        self.assertEqual(response.status_code, 401)

    def test_correct_password_from_customer_is_not_a_failure(self):  # T6-14
        customer = User.objects.create_user(
            username="cust2",
            email="cust2@example.com",
            password=PASSWORD,
            email_verified=True,
        )
        for _ in range(5):
            self.client.post("/admin/login/", {"username": "cust2", "password": PASSWORD})
        customer.refresh_from_db()
        self.assertEqual(customer.failed_login_count, 0)
        self.assertIsNone(customer.locked_until)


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

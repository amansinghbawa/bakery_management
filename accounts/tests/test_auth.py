"""Task 02 API and service tests: registration, login, lockout, refresh, /me."""

import ipaddress
from datetime import timedelta

import time_machine
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import User

PASSWORD = "correct-horse-battery-42"
URLCONF = "accounts.tests.urls_test"


@override_settings(ROOT_URLCONF=URLCONF)
class AuthTestCase(APITestCase):
    def setUp(self):
        cache.clear()  # throttle counters must not leak between tests
        self._n = 0

    def next_ip(self):
        # A fresh public address per request keeps the per-IP login limit out of lockout tests.
        self._n += 1
        return str(ipaddress.IPv4Address("198.51.100.1") + self._n)

    def make_user(self, username="ana", email="ana@example.com"):
        return User.objects.create_user(username=username, email=email, password=PASSWORD)

    def login(self, username, password=PASSWORD, ip=None):
        return self.client.post(
            "/api/v1/auth/token/",
            {"username": username, "password": password},
            format="json",
            REMOTE_ADDR=ip or self.next_ip(),
        )

    def authenticate(self, user):
        access = self.login(user.username).json()["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")


class RegistrationTests(AuthTestCase):
    def register(self, username, email, password="a-long-enough-pass-1"):
        return self.client.post(
            "/api/v1/auth/register/",
            {"username": username, "email": email, "password": password},
            format="json",
        )

    def test_role_in_body_is_ignored(self):  # T2-01
        response = self.client.post(
            "/api/v1/auth/register/",
            {
                "username": "eve",
                "email": "eve@example.com",
                "password": "a-long-enough-pass-1",
                "role": "ADMIN",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(User.objects.get(username="eve").role, "CUSTOMER")

    def test_eleven_character_password_rejected(self):  # T2-02
        response = self.register("ana2", "ana2@example.com", password="elevenchars")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "validation_error")

    def test_common_password_rejected(self):  # T2-03
        response = self.register("ana3", "ana3@example.com", password="password1234")
        self.assertEqual(response.status_code, 400)
        self.assertIn("password", response.json()["error"]["details"])

    def test_duplicate_email_is_rejected(self):  # T2-04
        self.make_user(email="taken@example.com")
        response = self.register("other", "Taken@Example.com")
        self.assertEqual(response.status_code, 400)
        self.assertIn("email", response.json()["error"]["details"])
        self.assertEqual(User.objects.count(), 1)

    def test_registration_returns_the_account_without_password(self):  # T2-05
        response = self.register("newbie", "new@example.com")
        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual((body["username"], body["email"]), ("newbie", "new@example.com"))
        self.assertNotIn("password", body)


class LoginAndLockoutTests(AuthTestCase):
    def test_correct_password_returns_tokens(self):  # T2-11
        self.make_user()
        response = self.login("ana")
        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.json())
        self.assertIn("refresh", response.json())

    def test_unknown_user_and_wrong_password_look_the_same(self):  # T2-12
        self.make_user()
        unknown = self.login("nobody")
        wrong = self.login("ana", password="wrong-password-value")
        self.assertEqual(unknown.status_code, wrong.status_code)
        self.assertEqual(unknown.json(), wrong.json())

    def test_five_failures_from_five_ips_lock_the_account(self):  # T2-13
        user = self.make_user()
        for i in range(5):
            self.login("ana", password="wrong-password-value", ip=f"203.0.113.{i + 1}")
        user.refresh_from_db()
        self.assertIsNotNone(user.locked_until)
        locked = self.login("ana", ip="203.0.113.99")
        self.assertEqual(locked.status_code, 401)  # correct password, still locked

    def test_lock_expires_after_fifteen_minutes(self):  # T2-14
        user = self.make_user()
        for _ in range(5):
            self.login("ana", password="wrong-password-value")
        with time_machine.travel(timezone.now() + timedelta(minutes=16), tick=False):
            response = self.login("ana")
            user.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(user.failed_login_count, 0)

    def test_success_resets_the_failure_counter(self):  # T2-15
        user = self.make_user()
        for _ in range(4):
            self.login("ana", password="wrong-password-value")
        self.assertEqual(self.login("ana").status_code, 200)
        for _ in range(4):
            self.login("ana", password="wrong-password-value")
        user.refresh_from_db()
        self.assertIsNone(user.locked_until)

    def test_refresh_token_cannot_be_reused_after_rotation(self):  # T2-16
        self.make_user()
        refresh = self.login("ana").json()["refresh"]
        first = self.client.post("/api/v1/auth/token/refresh/", {"refresh": refresh}, format="json")
        self.assertEqual(first.status_code, 200)
        second = self.client.post(
            "/api/v1/auth/token/refresh/", {"refresh": refresh}, format="json"
        )
        self.assertEqual(second.status_code, 401)

    def test_refresh_after_logout_fails(self):  # T2-17
        self.make_user()
        refresh = self.login("ana").json()["refresh"]
        out = self.client.post("/api/v1/auth/token/blacklist/", {"refresh": refresh}, format="json")
        self.assertEqual(out.status_code, 200)
        again = self.client.post("/api/v1/auth/token/refresh/", {"refresh": refresh}, format="json")
        self.assertEqual(again.status_code, 401)

    def test_expired_access_token_is_rejected(self):  # T2-18
        self.make_user()
        access = self.login("ana").json()["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        with time_machine.travel(timezone.now() + timedelta(minutes=16), tick=False):
            response = self.client.get("/api/v1/auth/me/")
        self.assertEqual(response.status_code, 401)


class MeAndPermissionTests(AuthTestCase):
    def test_new_customer_can_use_customer_endpoints(self):  # T2-19
        user = self.make_user()
        self.authenticate(user)
        response = self.client.post("/api/v1/test/orders/", {}, format="json")
        self.assertEqual(response.status_code, 200)

    def test_patch_cannot_change_role_or_email(self):  # T2-20
        user = self.make_user()
        self.authenticate(user)
        response = self.client.patch(
            "/api/v1/auth/me/",
            {"username": "ana-new", "role": "ADMIN", "email": "other@example.com"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        user.refresh_from_db()
        self.assertEqual(user.username, "ana-new")
        self.assertEqual(user.role, "CUSTOMER")
        self.assertEqual(user.email, "ana@example.com")

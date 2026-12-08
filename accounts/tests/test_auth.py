"""Task 02 API and service tests: registration, login, token expiry, /me."""

from datetime import timedelta

import time_machine
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import User

PASSWORD = "correct-horse-battery-42"
URLCONF = "accounts.tests.urls_test"


@override_settings(ROOT_URLCONF=URLCONF)
class AuthTestCase(APITestCase):
    def make_user(self, username="ana", email="ana@example.com"):
        return User.objects.create_user(username=username, email=email, password=PASSWORD)

    def login(self, username, password=PASSWORD):
        return self.client.post(
            "/api/v1/auth/token/", {"username": username, "password": password}, format="json"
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


class LoginTests(AuthTestCase):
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

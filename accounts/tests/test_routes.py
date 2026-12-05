"""Route declaration test (base version). Task 07 extends it to every endpoint."""

from django.test import SimpleTestCase
from django.urls import resolve

EXPECTED_VIEWS = {
    "/api/v1/auth/register/": "RegisterView",
    "/api/v1/auth/verify-email/": "VerifyEmailView",
    "/api/v1/auth/verify-email/resend/": "ResendVerificationView",
    "/api/v1/auth/token/": "LoginView",
    "/api/v1/auth/token/refresh/": "TokenRefreshView",
    "/api/v1/auth/token/blacklist/": "TokenBlacklistView",
    "/api/v1/auth/me/": "MeView",
}


class RouteDeclarationTests(SimpleTestCase):
    def test_auth_routes_resolve_to_expected_views(self):
        for path, view_name in EXPECTED_VIEWS.items():
            with self.subTest(path=path):
                self.assertEqual(resolve(path).func.view_class.__name__, view_name)

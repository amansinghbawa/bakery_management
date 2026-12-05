"""T2-22 to T2-26: per-IP middleware, allowlist, spoofed headers, and Redis failure."""

from unittest import mock

import time_machine
from django.core.cache import cache
from django.test import RequestFactory, override_settings
from rest_framework.test import APITestCase

from accounts.models import User
from common.throttles import LoginThrottle

PASSWORD = "correct-horse-battery-42"
URLCONF = "accounts.tests.urls_test"
# A fixed time in the middle of a minute keeps the fixed-window counter from rolling over mid-test.
FIXED_TIME = "2026-01-01 12:00:30"


@override_settings(ROOT_URLCONF=URLCONF)
@time_machine.travel(FIXED_TIME, tick=False)
class ThrottleAPITests(APITestCase):
    def setUp(self):
        cache.clear()
        User.objects.create_user(
            username="ana", email="ana@example.com", password=PASSWORD, email_verified=True
        )

    def login(self, ip, password=PASSWORD, **extra):
        return self.client.post(
            "/api/v1/auth/token/",
            {"username": "ana", "password": password},
            format="json",
            REMOTE_ADDR=ip,
            **extra,
        )

    def test_301st_request_from_one_ip_is_throttled(self):  # T2-22
        ip = "203.0.113.50"
        for _ in range(300):
            self.assertEqual(self.client.get("/healthz/", REMOTE_ADDR=ip).status_code, 200)
        self.assertEqual(self.client.get("/healthz/", REMOTE_ADDR=ip).status_code, 429)

    def test_sixth_login_from_one_ip_is_throttled(self):  # T2-23
        for _ in range(5):
            self.assertEqual(self.login("203.0.113.60").status_code, 200)
        self.assertEqual(self.login("203.0.113.60").status_code, 429)

    def test_allowlisted_ip_skips_general_limit_but_not_login(self):  # T2-24
        for _ in range(301):
            self.assertEqual(self.client.get("/healthz/", REMOTE_ADDR="10.0.0.5").status_code, 200)
        for _ in range(5):
            self.assertEqual(self.login("10.0.0.5").status_code, 200)
        self.assertEqual(self.login("10.0.0.5").status_code, 429)

    def test_spoofed_forwarded_for_counts_against_real_peer(self):  # T2-25
        for i in range(5):
            self.assertEqual(
                self.login("203.0.113.70", HTTP_X_FORWARDED_FOR=f"10.1.1.{i + 1}").status_code, 200
            )
        spoofed = self.login("203.0.113.70", HTTP_X_FORWARDED_FOR="10.9.9.9")
        self.assertEqual(spoofed.status_code, 429)


class RedisFailureTests(APITestCase):
    def test_redis_error_allows_request_and_logs_scope(self):  # T2-26
        cache.clear()
        throttle = LoginThrottle()
        broken = mock.Mock()
        broken.get.side_effect = ConnectionError("redis unreachable")
        throttle.cache = broken
        request = RequestFactory().post("/api/v1/auth/token/", REMOTE_ADDR="203.0.113.80")
        with self.assertLogs("throttle", level="ERROR") as logs:
            self.assertTrue(throttle.allow_request(request, view=None))
        self.assertEqual(logs.records[0].scope, "login")

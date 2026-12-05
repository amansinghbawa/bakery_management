"""API foundation: error shape, pagination, health, and money helper."""
from decimal import Decimal
from unittest.mock import patch

from django.db import DatabaseError
from django.test import SimpleTestCase, TestCase, override_settings

from common.decimals import quantize_money


class NotFoundTests(TestCase):
    def test_unknown_url_returns_json_error(self):  # T1-03
        response = self.client.get("/does-not-exist/")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"]["code"], "not_found")


@override_settings(ROOT_URLCONF="common.tests.urls_test")
class ApiErrorAndPaginationTests(TestCase):
    def test_unhandled_error_returns_generic_500(self):  # T1-04
        response = self.client.get("/boom/")
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json()["error"]["code"], "server_error")
        self.assertNotIn("secret internal detail", response.content.decode())

    def test_default_page_size_is_20(self):  # T1-07
        response = self.client.get("/items/")
        self.assertEqual(len(response.json()["results"]), 20)

    def test_page_size_is_clamped_to_100(self):  # T1-08
        response = self.client.get("/items/?page_size=500")
        self.assertEqual(len(response.json()["results"]), 100)


class HealthTests(TestCase):
    def test_healthz_ok_when_database_reachable(self):  # T1-05
        response = self.client.get("/healthz/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_healthz_503_when_database_down(self):  # T1-06
        with patch("common.health.connection") as connection:
            connection.cursor.side_effect = DatabaseError("down")
            response = self.client.get("/healthz/")
        self.assertEqual(response.status_code, 503)


class MoneyTests(SimpleTestCase):
    def test_rounds_half_up(self):  # T1-09
        self.assertEqual(quantize_money(Decimal("2.345")), Decimal("2.35"))
        self.assertEqual(quantize_money(Decimal("2.344")), Decimal("2.34"))

    def test_rejects_float(self):
        with self.assertRaises(TypeError):
            quantize_money(2.345)

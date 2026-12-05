"""Task 07 checks: T7-01 to T7-04 and T7-11."""

import logging
from decimal import Decimal
from io import StringIO

from django.core.cache import cache
from django.core.management import call_command
from django.db import connection
from django.test import SimpleTestCase, override_settings
from django.test.utils import CaptureQueriesContext
from rest_framework.generics import ListAPIView
from rest_framework.test import APITestCase

from catalog.tests.factories import PASSWORD, make_admin, make_item, make_user
from common.logging import RedactSecretsFilter, redact
from common.routes import exposed_actions, iter_patterns, undeclared_routes
from common.tests import urls_undeclared
from discounts.models import DiscountRule
from inventory.services import adjust_stock
from orders.services import place_order


class RouteDeclarationTests(SimpleTestCase):
    def test_every_route_declares_required_codes(self):  # T7-01 (real URL conf)
        self.assertEqual(undeclared_routes(), [])

    def test_an_undeclared_action_is_reported(self):  # T7-01 (temporary undeclared view)
        offenders = undeclared_routes(urls_undeclared.urlpatterns)
        self.assertEqual(offenders, ["forgot/: ForgotCodesView.post has no required_codes"])


# Plan section 5 endpoint table.
# One row per endpoint: method, path, body, then status for each role.
ROLES = ("anonymous", "customer", "admin")
MATRIX = [
    ("GET", "/api/v1/products/", None, (401, 200, 403)),
    ("POST", "/api/v1/orders/", "order", (401, 201, 403)),
    ("GET", "/api/v1/orders/", None, (401, 200, 403)),
    ("GET", "/api/v1/orders/{order}/", None, (401, 200, 403)),
    ("GET", "/api/v1/orders/{order}/bill/", None, (401, 200, 403)),
    ("GET", "/api/v1/admin/orders/", None, (401, 403, 200)),
    ("POST", "/api/v1/admin/bakery-items/", "item", (401, 403, 201)),
    ("GET", "/api/v1/admin/ingredients/", None, (401, 403, 200)),
    ("GET", "/api/v1/admin/inventory/", None, (401, 403, 200)),
    ("POST", "/api/v1/admin/bakery-items/{item}/stock/", "stock", (401, 403, 200)),
    ("GET", "/api/v1/admin/inventory/movements/", None, (401, 403, 200)),
    ("PATCH", "/api/v1/admin/discount-rules/{rule}/", "rule", (401, 403, 200)),
    ("GET", "/api/v1/auth/me/", None, (401, 200, 200)),
]


class PermissionMatrixTests(APITestCase):  # T7-02
    def setUp(self):
        cache.clear()
        self.users = {
            "anonymous": None,
            "customer": make_user("cust"),
            "admin": make_admin(),
        }
        self.item = make_item("Cupcake")
        adjust_stock(target=self.item, delta=50, reason="RESTOCK")
        self.order, _ = place_order(
            self.users["customer"], [{"bakery_item": self.item.pk, "quantity": 1}]
        )
        self.rule = DiscountRule.objects.create(
            name="r", discount_type="PERCENT", value=Decimal("5")
        )
        flour = self.item.recipe_lines.first().ingredient
        self.bodies = {
            "order": {"items": [{"bakery_item": self.item.pk, "quantity": 1}]},
            "stock": {"delta": "1", "reason": "RESTOCK"},
            "rule": {"priority": 2},
            "item": {
                "name": "Matrix item",
                "category": "cakes",
                "batch_size": "100",
                "units_per_batch": 10,
                "selling_price": "5.00",
                "recipe": [{"ingredient": flour.pk, "percentage": "100.00"}],
            },
        }

    def test_matrix(self):
        ids = {"order": self.order.pk, "item": self.item.pk, "rule": self.rule.pk}
        for method, template, body_key, statuses in MATRIX:
            path = template.format(**ids)
            for role, expected in zip(ROLES, statuses, strict=True):
                with self.subTest(endpoint=f"{method} {template}", role=role):
                    self.client.force_authenticate(self.users[role])
                    body = self.bodies.get(body_key)
                    response = (
                        self.client.generic(method, path, data=None, format="json")
                        if body is None
                        else getattr(self.client, method.lower())(path, body, format="json")
                    )
                    self.assertEqual(response.status_code, expected, response.content[:200])

    def test_other_customer_gets_404(self):
        self.client.force_authenticate(make_user("bob"))
        self.assertEqual(self.client.get(f"/api/v1/orders/{self.order.pk}/").status_code, 404)


def list_routes():
    """Paths of every API list endpoint: viewset "list" actions and ListAPIView subclasses."""
    paths = []
    for route, callback in iter_patterns():
        cls = getattr(callback, "cls", None)
        if cls is None or not route.startswith("api/v1/") or "<" in route or "(?P" in route:
            continue
        if "list" in exposed_actions(callback) or issubclass(cls, ListAPIView):
            paths.append("/" + route.replace("^", "").replace("$", ""))
    return paths


class PaginationTests(APITestCase):  # T7-03
    def test_every_list_endpoint_is_paginated(self):
        admin, customer = make_admin(), make_user("cust")
        paths = list_routes()
        # Seven list endpoints; the inventory summary is one document. Update when adding one.
        self.assertEqual(len(paths), 7, paths)
        for path in paths:
            self.client.force_authenticate(admin if "/admin/" in path else customer)
            with self.subTest(path=path):
                body = self.client.get(path).json()
                self.assertEqual(set(body), {"count", "next", "previous", "results"})


class LoggingHygieneTests(APITestCase):  # T7-04
    def test_flows_log_no_secrets(self):
        cache.clear()
        item = make_item("Cupcake")
        adjust_stock(target=item, delta=10, reason="RESTOCK")
        with self.assertLogs(level="DEBUG") as logs:
            logging.getLogger("probe").debug("start")
            self.client.post(
                "/api/v1/auth/register/",
                {
                    "username": "zoe",
                    "email": "zoe@example.com",
                    "password": PASSWORD,
                },
                format="json",
            )
            tokens = self.client.post(
                "/api/v1/auth/token/", {"username": "zoe", "password": PASSWORD}, format="json"
            ).json()
            self.client.post(
                "/api/v1/auth/token/",
                {"username": "zoe", "password": "wrong-pass-x"},
                format="json",
            )
            self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
            self.client.post(
                "/api/v1/orders/",
                {"items": [{"bakery_item": item.pk, "quantity": 1}]},
                format="json",
            )
            self.client.get("/api/v1/auth/me/", HTTP_AUTHORIZATION="Bearer not-a-token")
        output = "\n".join(logs.output)
        for secret in (
            PASSWORD,
            "wrong-pass-x",
            tokens["access"],
            tokens["refresh"],
            "not-a-token",
        ):
            self.assertNotIn(secret, output)

    def test_filter_redacts_common_secret_shapes(self):
        jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.c2lnbmF0dXJl"
        samples = {
            f"Authorization: Bearer {jwt}": jwt,
            "password=hunter2-secret": "hunter2-secret",
            '{"refresh": "abc.def.ghi"}': "abc.def.ghi",
            "/api/v1/products/?token=1:abc:xyz": "1:abc:xyz",
        }
        for text, secret in samples.items():
            with self.subTest(text=text):
                self.assertNotIn(secret, redact(text))

    def test_dev_server_request_log_is_redacted(self):
        logger = logging.getLogger("django.server")
        stream = StringIO()
        handler = logger.handlers[0]
        original, handler.stream = handler.stream, stream
        try:
            logger.info('"GET /api/v1/products/?token=1%3Aabc%3Axyz HTTP/1.1" 200 28')
        finally:
            handler.stream = original
        self.assertNotIn("1%3Aabc%3Axyz", stream.getvalue())
        self.assertIn("[REDACTED]", stream.getvalue())

    def test_console_handler_has_the_filter(self):
        handlers = logging.getLogger().handlers
        self.assertTrue(
            any(isinstance(f, RedactSecretsFilter) for h in handlers for f in h.filters)
        )

    def test_filter_rewrites_records(self):
        stream = StringIO()
        handler = logging.StreamHandler(stream)
        handler.addFilter(RedactSecretsFilter())
        logger = logging.getLogger("redact-probe")
        logger.addHandler(handler)
        try:
            logger.warning("login with password=%s", "s3cret-value")
        finally:
            logger.removeHandler(handler)
        self.assertNotIn("s3cret-value", stream.getvalue())


@override_settings(ROOT_URLCONF="config.urls")
class BillQueryBudgetTests(APITestCase):  # T7-11
    def test_bill_query_count_does_not_grow_with_lines(self):
        cache.clear()
        customer = make_user("ana")
        self.client.force_authenticate(customer)
        items = [make_item(f"Item {i}") for i in range(10)]
        for item in items:
            adjust_stock(target=item, delta=5, reason="RESTOCK")
        small, _ = place_order(customer, [{"bakery_item": items[0].pk, "quantity": 1}])
        big, _ = place_order(customer, [{"bakery_item": i.pk, "quantity": 1} for i in items])
        with CaptureQueriesContext(connection) as one:
            self.client.get(f"/api/v1/orders/{small.pk}/bill/")
        with CaptureQueriesContext(connection) as ten:
            self.client.get(f"/api/v1/orders/{big.pk}/bill/")
        self.assertEqual(len(one), len(ten))


class SeedDemoTests(APITestCase):
    def test_seed_demo_is_idempotent_and_keeps_the_ledger_invariant(self):
        from catalog.models import BakeryItem
        from inventory.tests.helpers import assert_ledger_matches_counter

        with override_settings(DEBUG=True):
            call_command("seed_demo", stdout=StringIO())
            call_command("seed_demo", stdout=StringIO())
        self.assertEqual(BakeryItem.objects.count(), 3)
        for item in BakeryItem.objects.all():
            assert_ledger_matches_counter(self, item)

    def test_seed_demo_refuses_without_debug(self):
        from django.core.management.base import CommandError

        with override_settings(DEBUG=False), self.assertRaises(CommandError):
            call_command("seed_demo", stdout=StringIO())

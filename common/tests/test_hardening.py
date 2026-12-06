"""Task 07 checks: T7-02 to T7-04, plus seed_demo."""

import logging
from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.test import override_settings
from django.urls import URLPattern, URLResolver, get_resolver
from rest_framework.generics import ListAPIView
from rest_framework.test import APITestCase

from catalog.tests.factories import PASSWORD, make_admin, make_item, make_user
from common.logging import RedactSecretsFilter, redact
from discounts.models import DiscountRule
from inventory.services import adjust_stock
from orders.services import place_order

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
    ("GET", "/api/v1/admin/categories/", None, (401, 403, 200)),
    ("POST", "/api/v1/admin/bakery-items/{item}/stock/", "stock", (401, 403, 200)),
    ("PATCH", "/api/v1/admin/discount-rules/{rule}/", "rule", (401, 403, 200)),
    ("GET", "/api/v1/auth/me/", None, (401, 200, 200)),
]


class PermissionMatrixTests(APITestCase):  # T7-02
    def setUp(self):
        self.users = {
            "anonymous": None,
            "customer": make_user("cust"),
            "admin": make_admin(),
        }
        self.item = make_item("Cupcake")
        adjust_stock(target=self.item, delta=50)
        self.order, _ = place_order(
            self.users["customer"], [{"bakery_item": self.item.pk, "quantity": 1}]
        )
        self.rule = DiscountRule.objects.create(
            name="r", discount_type="PERCENT", value=Decimal("5")
        )
        flour = self.item.recipe_lines.first().ingredient
        self.bodies = {
            "order": {"items": [{"bakery_item": self.item.pk, "quantity": 1}]},
            "stock": {"delta": 1},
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


def iter_patterns(patterns=None, prefix=""):
    """Yield (path, callback) for every URL pattern, skipping the Django Admin site."""
    for entry in patterns if patterns is not None else get_resolver().url_patterns:
        if isinstance(entry, URLResolver):
            if entry.app_name != "admin":
                yield from iter_patterns(entry.url_patterns, prefix + str(entry.pattern))
        elif isinstance(entry, URLPattern):
            yield prefix + str(entry.pattern), entry.callback


def list_endpoints():
    """Paths of every API list endpoint: viewset "list" actions and ListAPIView subclasses."""
    paths = []
    for path, callback in iter_patterns():
        cls = getattr(callback, "cls", None)
        if cls is None or not path.startswith("api/v1/") or "<" in path or "(?P" in path:
            continue
        actions = getattr(callback, "actions", None) or {}
        if actions.get("get") == "list" or issubclass(cls, ListAPIView):
            paths.append("/" + path.replace("^", "").replace("$", ""))
    return paths


class PaginationTests(APITestCase):  # T7-03
    def test_every_list_endpoint_is_paginated(self):
        admin, customer = make_admin(), make_user("cust")
        paths = list_endpoints()
        # Update when adding a list endpoint.
        self.assertEqual(len(paths), 7, paths)
        for path in paths:
            self.client.force_authenticate(admin if "/admin/" in path else customer)
            with self.subTest(path=path):
                body = self.client.get(path).json()
                self.assertEqual(set(body), {"count", "next", "previous", "results"})


class LoggingHygieneTests(APITestCase):  # T7-04
    def test_flows_log_no_secrets(self):
        item = make_item("Cupcake")
        adjust_stock(target=item, delta=10)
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


class SeedDemoTests(APITestCase):
    def test_seed_demo_is_idempotent(self):
        from catalog.models import BakeryItem

        with override_settings(DEBUG=True):
            call_command("seed_demo", stdout=StringIO())
            call_command("seed_demo", stdout=StringIO())
        self.assertEqual(BakeryItem.objects.count(), 4)
        stock = dict(BakeryItem.objects.values_list("name", "stock_quantity"))
        self.assertEqual(
            stock,
            {
                "Chocolate Cupcake": 50,
                "Butter Croissant": 30,
                "Plain Bread": 10,
                "Vanilla Sponge": 12,
            },
        )
        # Grams, ml, and pieces in one recipe: 4 eggs and 97.087 ml of milk.
        sponge = BakeryItem.objects.get(name="Vanilla Sponge")
        self.assertEqual(str(sponge.cost_price), "6.68")

    def test_seed_demo_refuses_without_debug(self):
        from django.core.management.base import CommandError

        with override_settings(DEBUG=False), self.assertRaises(CommandError):
            call_command("seed_demo", stdout=StringIO())

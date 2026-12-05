"""T4-07 to T4-12: inventory admin endpoints."""

from datetime import datetime
from zoneinfo import ZoneInfo

import time_machine
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APITestCase

from catalog.tests.factories import make_admin, make_ingredient, make_item, make_user
from inventory.models import InventoryMovement
from inventory.services import adjust_stock
from inventory.tests.helpers import assert_ledger_matches_counter

SUMMARY = "/api/v1/admin/inventory/"
MOVEMENTS = "/api/v1/admin/inventory/movements/"
IST = ZoneInfo("Asia/Kolkata")


class InventoryAPITests(APITestCase):
    def setUp(self):
        self.admin = make_admin()
        self.client.force_authenticate(self.admin)

    def test_restock_item_through_api(self):
        item = make_item("Cupcake")
        response = self.client.post(
            f"/api/v1/admin/bakery-items/{item.pk}/stock/",
            {"delta": "10", "reason": "RESTOCK"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["stock_quantity"], "10")
        self.assertEqual(InventoryMovement.objects.get().actor, self.admin)

    def test_adjustment_below_zero_is_409(self):
        item = make_item("Cupcake")
        response = self.client.post(
            f"/api/v1/admin/bakery-items/{item.pk}/stock/",
            {"delta": "-1", "reason": "ADJUSTMENT"},
            format="json",
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "insufficient_stock")

    def test_order_reason_is_not_accepted_from_admin(self):
        item = make_item("Cupcake")
        response = self.client.post(
            f"/api/v1/admin/bakery-items/{item.pk}/stock/",
            {"delta": "5", "reason": "ORDER"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_zero_delta_through_api_is_400(self):
        item = make_item("Cupcake")
        response = self.client.post(
            f"/api/v1/admin/bakery-items/{item.pk}/stock/",
            {"delta": "0", "reason": "RESTOCK"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_restock_ingredient(self):  # T4-10
        flour = make_ingredient("Flour")
        response = self.client.post(
            f"/api/v1/admin/ingredients/{flour.pk}/stock/",
            {"delta": "2500.5", "reason": "RESTOCK"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        movement = InventoryMovement.objects.get()
        self.assertEqual((movement.ingredient, movement.bakery_item), (flour, None))
        assert_ledger_matches_counter(self, flour)

    @override_settings(INVENTORY_LOW_STOCK_THRESHOLD=5)
    def test_summary_flags_items_at_threshold(self):  # T4-07
        at = make_item("At")
        above = make_item("Above")
        adjust_stock(target=at, delta=5, reason="RESTOCK")
        adjust_stock(target=above, delta=6, reason="RESTOCK")
        body = self.client.get(SUMMARY).json()
        flags = {row["name"]: row["low_stock"] for row in body["bakery_items"]}
        self.assertEqual(flags, {"At": True, "Above": False})

    def test_movements_filtered_by_business_date(self):  # T4-08
        item = make_item("Cupcake")
        # 23:30 IST on 4 Dec is 18:00 UTC; 00:30 IST on 5 Dec is 19:00 UTC on 4 Dec.
        with time_machine.travel(datetime(2026, 12, 4, 23, 30, tzinfo=IST), tick=False):
            adjust_stock(target=item, delta=1, reason="RESTOCK", note="day-4")
        with time_machine.travel(datetime(2026, 12, 5, 0, 30, tzinfo=IST), tick=False):
            adjust_stock(target=item, delta=1, reason="RESTOCK", note="day-5")
        body = self.client.get(
            MOVEMENTS, {"date_from": "2026-12-05", "date_to": "2026-12-05"}
        ).json()
        self.assertEqual([m["note"] for m in body["results"]], ["day-5"])
        self.assertEqual(self.client.get(MOVEMENTS, {"date_from": "bad"}).status_code, 400)

    def test_movements_filtered_by_item(self):
        a, b = make_item("A"), make_item("B")
        adjust_stock(target=a, delta=1, reason="RESTOCK")
        adjust_stock(target=b, delta=2, reason="RESTOCK")
        body = self.client.get(MOVEMENTS, {"bakery_item": b.pk}).json()
        self.assertEqual([m["target_name"] for m in body["results"]], ["B"])

    def test_movements_are_paginated(self):  # T4-11
        item = make_item("Cupcake")
        for _ in range(25):
            adjust_stock(target=item, delta=1, reason="RESTOCK")
        body = self.client.get(MOVEMENTS).json()
        self.assertEqual((body["count"], len(body["results"])), (25, 20))

    def test_summary_query_count_is_constant(self):  # T4-12
        for i in range(2):
            make_item(f"Small {i}")
        with CaptureQueriesContext(connection) as small:
            self.client.get(SUMMARY)
        for i in range(18):
            make_item(f"More {i}")
        with CaptureQueriesContext(connection) as big:
            self.client.get(SUMMARY)
        self.assertEqual(len(small), len(big))

    def test_customer_cannot_read_ledger(self):  # T4-09
        self.client.force_authenticate(make_user("cust"))
        self.assertEqual(self.client.get(MOVEMENTS).status_code, 403)
        self.assertEqual(self.client.get(SUMMARY).status_code, 403)

    def test_service_role_can_view_summary_but_not_ledger(self):
        self.client.force_authenticate(make_user("svc", role="SERVICE"))
        self.assertEqual(self.client.get(SUMMARY).status_code, 200)
        self.assertEqual(self.client.get(MOVEMENTS).status_code, 403)

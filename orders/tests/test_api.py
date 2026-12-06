"""Orders API: T5-16, T5-17, T5-19 to T5-21, T5-25 to T5-28, T5-31, T5-33, T5-35."""

from decimal import Decimal

from rest_framework.test import APITestCase

from catalog.tests.factories import make_admin, make_item, make_user
from discounts.models import DiscountRule
from inventory.services import adjust_stock

ORDERS = "/api/v1/orders/"
COST_KEYS = {"cost", "unit_cost", "line_cost", "total_cost", "cost_price", "margin_percent"}


def keys_in(obj):
    if isinstance(obj, dict):
        return set(obj) | set().union(*(keys_in(v) for v in obj.values()))
    if isinstance(obj, list):
        return set().union(*(keys_in(v) for v in obj)) if obj else set()
    return set()


class OrderAPITests(APITestCase):
    def setUp(self):
        self.customer = make_user("ana")
        self.client.force_authenticate(self.customer)
        self.item = make_item("Cupcake", price="45.00")
        adjust_stock(target=self.item, delta=100)

    def place(self, items=None, key=None, **body):
        payload = {"items": items or [{"bakery_item": self.item.pk, "quantity": 2}], **body}
        headers = {"HTTP_IDEMPOTENCY_KEY": key} if key else {}
        return self.client.post(ORDERS, payload, format="json", **headers)

    def test_place_order_returns_bill(self):
        response = self.place()
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["grand_total"], "90.00")

    def test_quantity_out_of_range(self):  # T5-16
        for qty in (0, -1, 101):
            with self.subTest(qty=qty):
                response = self.place([{"bakery_item": self.item.pk, "quantity": qty}])
                self.assertEqual(response.status_code, 400)

    def test_too_many_lines(self):  # T5-17
        items = [{"bakery_item": i + 1, "quantity": 1} for i in range(51)]
        self.assertEqual(self.place(items).status_code, 400)

    def test_merged_quantity_above_cap(self):
        items = [{"bakery_item": self.item.pk, "quantity": 60}] * 2
        self.assertEqual(self.place(items).status_code, 400)

    def test_client_price_is_ignored(self):  # T5-19
        response = self.place(
            [{"bakery_item": self.item.pk, "quantity": 1, "unit_price": "0.01"}], grand_total="0.01"
        )
        self.assertEqual(response.json()["lines"][0]["unit_price"], "45.00")

    def test_replay_returns_same_order_and_deducts_once(self):  # T5-20
        first = self.place(key="abc-123")
        second = self.place(key="abc-123")
        self.assertEqual((first.status_code, second.status_code), (201, 200))
        self.assertEqual(first.json()["order_id"], second.json()["order_id"])
        self.item.refresh_from_db()
        self.assertEqual(self.item.stock_quantity, 98)

    def test_same_key_different_payload(self):  # T5-21
        self.place(key="abc-123")
        response = self.place([{"bakery_item": self.item.pk, "quantity": 3}], key="abc-123")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "idempotency_conflict")

    def test_insufficient_stock_is_409(self):
        response = self.place(
            [
                {"bakery_item": self.item.pk, "quantity": 100},
                {"bakery_item": self.item.pk, "quantity": 1},
            ]
        )
        self.assertEqual(response.status_code, 400)  # merged 101 exceeds the per-item cap
        response = self.place([{"bakery_item": self.item.pk, "quantity": 99}])
        response = self.place([{"bakery_item": self.item.pk, "quantity": 5}])
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["details"]["lines"][0]["available"], 1)

    def test_unknown_item_is_400(self):
        self.assertEqual(self.place([{"bakery_item": 99999, "quantity": 1}]).status_code, 400)

    def test_no_cost_fields_for_customers(self):  # T5-25
        order_id = self.place().json()["order_id"]
        for path in (ORDERS, f"{ORDERS}{order_id}/", f"{ORDERS}{order_id}/bill/"):
            with self.subTest(path=path):
                body = self.client.get(path).json()
                self.assertFalse(keys_in(body) & COST_KEYS)

    def test_admin_order_list_has_cost_and_margin(self):  # T5-26
        self.place()
        self.client.force_authenticate(make_admin())
        order = self.client.get("/api/v1/admin/orders/").json()["results"][0]
        self.assertIn("margin_percent", order)
        self.assertIn("line_cost", order["lines"][0])
        self.assertIn("margin_percent", order["lines"][0])

    def test_admin_order_filters_reject_bad_values(self):
        self.place()
        self.client.force_authenticate(make_admin())
        for params in ({"customer": "abc"}, {"customer": "-1"}, {"date_from": "2026-13-01"}):
            with self.subTest(params=params):
                response = self.client.get("/api/v1/admin/orders/", params)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["error"]["code"], "validation_error")
        own = self.client.get("/api/v1/admin/orders/", {"customer": self.customer.pk}).json()
        self.assertEqual(own["count"], 1)

    def test_quantity_cap_has_one_source(self):
        from orders.models import MAX_QTY_PER_LINE, OrderLine
        from orders.serializers import OrderItemInputSerializer

        field = OrderItemInputSerializer().fields["quantity"]
        self.assertEqual(field.max_value, MAX_QTY_PER_LINE)
        constraint = next(c for c in OrderLine._meta.constraints if c.name == "line_quantity_range")
        self.assertIn(("quantity__lte", MAX_QTY_PER_LINE), constraint.condition.children)
        adjust_stock(target=self.item, delta=MAX_QTY_PER_LINE)
        at_cap = self.place([{"bakery_item": self.item.pk, "quantity": MAX_QTY_PER_LINE}])
        self.assertEqual(at_cap.status_code, 201, at_cap.content)

    def test_other_customers_order_is_404(self):  # T5-27
        order_id = self.place().json()["order_id"]
        self.client.force_authenticate(make_user("bob"))
        self.assertEqual(self.client.get(f"{ORDERS}{order_id}/").status_code, 404)
        self.assertEqual(self.client.get(f"{ORDERS}{order_id}/bill/").status_code, 404)

    def test_history_is_paginated_newest_first_and_own_only(self):  # T5-28
        bob = make_user("bob")
        for _ in range(25):
            self.place([{"bakery_item": self.item.pk, "quantity": 1}])
        self.client.force_authenticate(bob)
        self.place([{"bakery_item": self.item.pk, "quantity": 1}])
        self.client.force_authenticate(self.customer)
        body = self.client.get(ORDERS).json()
        ids = [o["id"] for o in body["results"]]
        self.assertEqual((body["count"], len(ids)), (25, 20))
        self.assertEqual(ids, sorted(ids, reverse=True))

    def test_admin_cannot_place_orders(self):  # T5-31
        self.client.force_authenticate(make_admin())
        self.assertEqual(self.place().status_code, 403)

    def test_bill_has_utc_and_business_time(self):  # T5-33
        bill = self.place().json()
        self.assertTrue(bill["created_at"].endswith("Z"))
        self.assertTrue(bill["created_at_local"].endswith("+05:30"))

    def test_renamed_rule_keeps_snapshot_name(self):  # T5-35
        rule = DiscountRule.objects.create(
            name="Old name", discount_type="FIXED", value=Decimal("5"), applies_to="ALL"
        )
        order_id = self.place().json()["order_id"]
        rule.name = "New name"
        rule.save()
        bill = self.client.get(f"{ORDERS}{order_id}/bill/").json()
        self.assertEqual(bill["lines"][0]["rule"], "Old name")

    def test_long_idempotency_key_is_rejected(self):
        self.assertEqual(self.place(key="x" * 65).status_code, 400)

    def test_item_with_orders_cannot_be_deleted_via_api(self):  # T5-34 (API)
        self.place()
        self.client.force_authenticate(make_admin())
        response = self.client.delete(f"/api/v1/admin/bakery-items/{self.item.pk}/")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "item_in_use")

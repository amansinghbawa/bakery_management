"""Discount rule admin API, including T5-36."""

from rest_framework.test import APITestCase

from catalog.tests.factories import make_admin, make_item, make_user

RULES = "/api/v1/admin/discount-rules/"


class DiscountRuleAPITests(APITestCase):
    def setUp(self):
        self.client.force_authenticate(make_admin())

    def test_create_update_delete(self):
        item = make_item("Cupcake")
        response = self.client.post(
            RULES,
            {
                "name": "Cupcake deal",
                "discount_type": "PERCENT",
                "value": "10",
                "applies_to": "ITEM",
                "bakery_item": item.pk,
                "min_quantity": 6,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        rule_id = response.json()["id"]
        patched = self.client.patch(f"{RULES}{rule_id}/", {"priority": 5}, format="json")
        self.assertEqual(patched.json()["priority"], 5)
        self.assertEqual(self.client.delete(f"{RULES}{rule_id}/").status_code, 204)

    def test_invalid_rules_are_rejected(self):
        bad = [
            {"applies_to": "ITEM"},  # no item
            {"applies_to": "CATEGORY"},  # no category
            {"value": "150"},  # percent above 100
            {"value": "0"},
            {"valid_from": "2026-12-10", "valid_until": "2026-12-01"},
        ]
        for extra in bad:
            payload = {"name": "x", "discount_type": "PERCENT", "value": "10", "applies_to": "ALL"}
            payload.update(extra)
            with self.subTest(extra=extra):
                response = self.client.post(RULES, payload, format="json")
                self.assertEqual(response.status_code, 400)

    def test_patch_cannot_create_an_invalid_window(self):
        rule = self.client.post(
            RULES,
            {
                "name": "Week",
                "discount_type": "FIXED",
                "value": "5",
                "applies_to": "ALL",
                "valid_from": "2026-12-01",
                "valid_until": "2026-12-07",
            },
            format="json",
        ).json()
        response = self.client.patch(
            f"{RULES}{rule['id']}/", {"valid_until": "2026-11-30"}, format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_customer_cannot_manage_rules(self):  # T5-36
        self.client.force_authenticate(make_user("cust"))
        response = self.client.post(RULES, {"name": "x"}, format="json")
        self.assertEqual(response.status_code, 403)

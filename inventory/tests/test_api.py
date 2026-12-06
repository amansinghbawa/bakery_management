"""The admin stock adjustment endpoint."""

from rest_framework.test import APITestCase

from catalog.tests.factories import make_admin, make_item


class StockAdjustAPITests(APITestCase):
    def setUp(self):
        self.admin = make_admin()
        self.client.force_authenticate(self.admin)
        self.item = make_item("Cupcake")
        self.url = f"/api/v1/admin/bakery-items/{self.item.pk}/stock/"

    def test_restock_item_through_api(self):
        response = self.client.post(self.url, {"delta": 10}, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(
            response.json(), {"id": self.item.pk, "name": "Cupcake", "stock_quantity": 10}
        )

    def test_adjustment_below_zero_is_409(self):
        response = self.client.post(self.url, {"delta": -1}, format="json")
        self.assertEqual(response.status_code, 409)
        error = response.json()["error"]
        self.assertEqual(error["code"], "insufficient_stock")
        self.assertEqual(error["details"], {"available": 0, "requested": 1})

    def test_zero_delta_through_api_is_400(self):
        self.assertEqual(self.client.post(self.url, {"delta": 0}, format="json").status_code, 400)

    def test_fractional_or_missing_delta_is_400(self):
        for body in ({"delta": "1.5"}, {}):
            with self.subTest(body=body):
                response = self.client.post(self.url, body, format="json")
                self.assertEqual(response.status_code, 400)
        self.item.refresh_from_db()
        self.assertEqual(self.item.stock_quantity, 0)

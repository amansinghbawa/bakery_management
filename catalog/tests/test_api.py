"""T3-11 to T3-17, T3-19 to T3-22: catalog admin and public product APIs."""

from rest_framework.test import APITestCase

from catalog.models import BakeryItem, RecipeLine
from catalog.tests.factories import make_admin, make_ingredient, make_item, make_user

ITEMS = "/api/v1/admin/bakery-items/"
INGREDIENTS = "/api/v1/admin/ingredients/"
PRODUCTS = "/api/v1/products/"


class CatalogAdminAPITests(APITestCase):
    def setUp(self):
        self.client.force_authenticate(make_admin())
        self.flour = make_ingredient("Flour", cost="0.0400")
        self.sugar = make_ingredient("Sugar", cost="0.0600")

    def item_payload(self, **overrides):
        payload = {
            "name": "Sponge Cake",
            "category": "cakes",
            "batch_size": "1000",
            "units_per_batch": 20,
            "selling_price": "45.00",
            "recipe": [
                {"ingredient": self.flour.pk, "percentage": "60.00"},
                {"ingredient": self.sugar.pk, "percentage": "40.00"},
            ],
        }
        payload.update(overrides)
        return payload

    def test_create_item_with_recipe(self):
        response = self.client.post(ITEMS, self.item_payload(), format="json")
        self.assertEqual(response.status_code, 201, response.content)
        # 0.04 x 600 + 0.06 x 400 = 48.00 per batch, 2.40 per unit.
        self.assertEqual(response.json()["cost_price"], "2.40")

    def test_recipe_totalling_99_99_is_rejected(self):
        payload = self.item_payload(
            recipe=[
                {"ingredient": self.flour.pk, "percentage": "60.00"},
                {"ingredient": self.sugar.pk, "percentage": "39.99"},
            ]
        )
        response = self.client.post(ITEMS, payload, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("recipe", response.json()["error"]["details"])
        self.assertFalse(BakeryItem.objects.exists())

    def test_unknown_ingredient_is_rejected(self):  # T3-11
        payload = self.item_payload(recipe=[{"ingredient": 99999, "percentage": "100.00"}])
        self.assertEqual(self.client.post(ITEMS, payload, format="json").status_code, 400)

    def test_inactive_ingredient_is_rejected(self):  # T3-21
        self.sugar.is_active = False
        self.sugar.save()
        response = self.client.post(ITEMS, self.item_payload(), format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("Sugar", str(response.json()["error"]["details"]["recipe"]))
        self.assertFalse(BakeryItem.objects.exists())

    def test_negative_ingredient_cost_is_rejected(self):  # T3-12
        response = self.client.post(
            INGREDIENTS, {"name": "Salt", "unit": "g", "cost_per_unit": "-1.00"}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "validation_error")

    def test_admin_detail_shows_recipe_cost_and_price(self):  # T3-13
        item = self.client.post(ITEMS, self.item_payload(), format="json").json()
        body = self.client.get(f"{ITEMS}{item['id']}/").json()
        self.assertEqual([line["percentage"] for line in body["recipe"]], ["60.00", "40.00"])
        self.assertEqual(body["cost_price"], "2.40")
        self.assertEqual(body["selling_price"], "45.00")
        self.assertEqual(body["margin_percent"], "94.67")

    def test_failed_recipe_replacement_keeps_old_recipe(self):  # T3-17
        item = make_item("Muffin", lines=[(self.flour, "100.00")])
        response = self.client.put(
            f"{ITEMS}{item.pk}/recipe/",
            {"recipe": [{"ingredient": self.sugar.pk, "percentage": "50.00"}]},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            list(RecipeLine.objects.filter(bakery_item=item).values_list("ingredient", flat=True)),
            [self.flour.pk],
        )

    def test_recipe_replacement(self):
        item = make_item("Scone", lines=[(self.flour, "100.00")])
        response = self.client.put(
            f"{ITEMS}{item.pk}/recipe/",
            {
                "recipe": [
                    {"ingredient": self.flour.pk, "percentage": "50.00"},
                    {"ingredient": self.sugar.pk, "percentage": "50.00"},
                ]
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["recipe"]), 2)

    def test_duplicate_item_name_is_400(self):  # T3-19
        self.client.post(ITEMS, self.item_payload(), format="json")
        response = self.client.post(ITEMS, self.item_payload(), format="json")
        self.assertEqual(response.status_code, 400)

    def test_deactivate_item(self):
        item = make_item("Tart")
        response = self.client.post(f"{ITEMS}{item.pk}/deactivate/")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["is_active"])

    def test_stock_is_read_only_through_catalog_api(self):
        item = make_item("Bun", stock=5)
        self.client.patch(f"{ITEMS}{item.pk}/", {"stock_quantity": 999}, format="json")
        item.refresh_from_db()
        self.assertEqual(item.stock_quantity, 5)

    def test_full_put_on_item_is_not_allowed(self):
        item = make_item("Roll")
        response = self.client.put(f"{ITEMS}{item.pk}/", self.item_payload(), format="json")
        self.assertEqual(response.status_code, 405)

    def test_edit_from_a_stale_copy_keeps_the_current_stock(self):  # T3-22
        item = make_item("Cupcake", stock=10)
        stale = BakeryItem.objects.get(pk=item.pk)
        # An order commits while the edit holds its copy.
        BakeryItem.objects.filter(pk=item.pk).update(stock_quantity=7)
        stale.name = "Renamed"
        stale.save()
        item.refresh_from_db()
        self.assertEqual((item.name, item.stock_quantity), ("Renamed", 7))

        body = {"selling_price": "50.00"}
        response = self.client.patch(f"{ITEMS}{item.pk}/", body, format="json")
        self.assertEqual(response.json()["stock_quantity"], 7)


class ProductPublicAPITests(APITestCase):
    def setUp(self):
        self.client.force_authenticate(make_user("cust"))

    def test_public_list_has_no_cost_or_ingredient_fields(self):  # T3-14
        make_item("Cupcake", stock=3)
        body = self.client.get(PRODUCTS).json()
        product = body["results"][0]
        self.assertFalse([k for k in product if k.startswith("cost") or "ingredient" in k])
        self.assertNotIn("recipe", product)
        self.assertNotIn("margin_percent", product)
        self.assertTrue(product["in_stock"])

    def test_inactive_items_are_hidden(self):  # T3-15
        make_item("Visible")
        hidden = make_item("Hidden", active=False)
        names = [p["name"] for p in self.client.get(PRODUCTS).json()["results"]]
        self.assertEqual(names, ["Visible"])
        self.assertEqual(self.client.get(f"{PRODUCTS}{hidden.pk}/").status_code, 404)

    def test_category_and_search_filters(self):
        make_item("Choc Cake", category="cakes")
        make_item("Rye Bread", category="bread")
        by_category = self.client.get(PRODUCTS, {"category": "bread"}).json()["results"]
        by_search = self.client.get(PRODUCTS, {"search": "choc"}).json()["results"]
        self.assertEqual([p["name"] for p in by_category], ["Rye Bread"])
        self.assertEqual([p["name"] for p in by_search], ["Choc Cake"])

    def test_customer_cannot_use_admin_endpoints(self):  # T3-16
        self.assertEqual(self.client.get(ITEMS).status_code, 403)
        self.assertEqual(self.client.get(INGREDIENTS).status_code, 403)

    def test_anonymous_product_list_is_401(self):  # T3-20
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(PRODUCTS).status_code, 401)

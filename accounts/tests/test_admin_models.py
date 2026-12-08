"""Task 06 tests for the catalog, discount, and order admins.

Covers T6-03, T6-05 to T6-07, T6-09, T6-10, T6-13, T6-16, and T6-19 to T6-22.
"""

import json
from unittest import mock

from django.contrib import admin
from django.test import TestCase

from catalog.models import BakeryItem
from catalog.tests.factories import make_category, make_ingredient, make_item, make_user
from inventory.services import adjust_stock
from orders.services import place_order

ITEM_ADD = "/admin/catalog/bakeryitem/add/"


class ModelAdminTests(TestCase):
    def setUp(self):
        self.boss = make_user("boss", role="ADMIN", is_staff=True, is_superuser=True)
        self.client.force_login(self.boss)
        self.flour = make_ingredient("Flour")
        self.sugar = make_ingredient("Sugar")
        self.cakes = make_category("cakes")

    def item_form(self, lines):
        data = {
            "name": "Admin Cake",
            "category": str(self.cakes.pk),
            "description": "",
            "batch_size": "1000",
            "units_per_batch": "10",
            "selling_price": "50.00",
            "is_active": "on",
            "recipe_lines-TOTAL_FORMS": str(len(lines)),
            "recipe_lines-INITIAL_FORMS": "0",
            "recipe_lines-MIN_NUM_FORMS": "0",
            "recipe_lines-MAX_NUM_FORMS": "1000",
        }
        for n, (ingredient, pct) in enumerate(lines):
            data[f"recipe_lines-{n}-ingredient"] = str(ingredient.pk)
            data[f"recipe_lines-{n}-percentage"] = pct
        return data

    def formset_errors(self, response):
        formset = response.context["inline_admin_formsets"][0].formset
        return " ".join(map(str, formset.non_form_errors())) + str(formset.errors)

    def test_every_registered_changelist_opens(self):  # T6-03
        for model in admin.site._registry:
            meta = model._meta
            with self.subTest(model=meta.label):
                url = f"/admin/{meta.app_label}/{meta.model_name}/"
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_create_item_with_valid_recipe(self):
        response = self.client.post(
            ITEM_ADD, self.item_form([(self.flour, "60.00"), (self.sugar, "40.00")])
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(BakeryItem.objects.get(name="Admin Cake").recipe_lines.count(), 2)

    def test_recipe_totalling_99_99_is_a_form_error(self):  # T6-05
        response = self.client.post(
            ITEM_ADD, self.item_form([(self.flour, "60.00"), (self.sugar, "39.99")])
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("must total 100.00", self.formset_errors(response))
        self.assertFalse(BakeryItem.objects.filter(name="Admin Cake").exists())

    def test_duplicate_ingredient_is_a_form_error(self):  # T6-06
        response = self.client.post(
            ITEM_ADD, self.item_form([(self.flour, "50.00"), (self.flour, "50.00")])
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(self.formset_errors(response).strip())
        self.assertFalse(BakeryItem.objects.filter(name="Admin Cake").exists())

    def test_deactivated_ingredient_is_a_form_error(self):  # T6-13
        self.sugar.is_active = False
        self.sugar.save()
        response = self.client.post(
            ITEM_ADD, self.item_form([(self.flour, "60.00"), (self.sugar, "40.00")])
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("Inactive ingredients cannot be used: Sugar", self.formset_errors(response))
        self.assertFalse(BakeryItem.objects.filter(name="Admin Cake").exists())

    def test_piece_line_must_be_whole_pieces(self):  # T6-19
        eggs = make_ingredient("Eggs", cost="6.0000", unit="piece", weight_in_gm="50")
        # 1000 g batch: 12.00% is 2.4 eggs; 10.00% is 2 eggs.
        response = self.client.post(
            ITEM_ADD, self.item_form([(self.flour, "88.00"), (eggs, "12.00")])
        )
        self.assertEqual(response.status_code, 200)
        errors = self.formset_errors(response)
        self.assertIn("Eggs: 12.00% is 2.4 pieces", errors)
        self.assertIn("10.00% (2)", errors)
        self.assertFalse(BakeryItem.objects.filter(name="Admin Cake").exists())

        response = self.client.post(
            ITEM_ADD, self.item_form([(self.flour, "90.00"), (eggs, "10.00")])
        )
        self.assertEqual(response.status_code, 302)

    def test_percentage_box_carries_piece_weights_for_the_dropdown(self):  # T6-20
        eggs = make_ingredient("Eggs", cost="6.0000", unit="piece", weight_in_gm="50")
        make_ingredient("Milk", cost="0.0500", unit="ml", weight_in_gm="1.03")
        response = self.client.get(ITEM_ADD)
        page = response.content.decode()
        self.assertIn("catalog/js/recipe_pieces.js", page)
        widget = response.context["inline_admin_formsets"][0].formset.empty_form["percentage"]
        weights = json.loads(widget.field.widget.attrs["data-piece-weights"])
        self.assertEqual(weights, {str(eggs.pk): "50.000"})  # pieces only

    def test_recipe_inline_shows_the_amount_in_a_batch(self):  # T6-21
        eggs = make_ingredient("Eggs", cost="6.0000", unit="piece", weight_in_gm="50")
        milk = make_ingredient("Milk", cost="0.0500", unit="ml", weight_in_gm="1.03")
        lines = [(self.flour, "80.00"), (eggs, "10.00"), (milk, "10.00")]
        item = make_item("Sponge", lines=lines, batch_size="1000")
        page = self.client.get(f"/admin/catalog/bakeryitem/{item.pk}/change/").content.decode()
        self.assertIn("Amount in a batch", page)
        self.assertIn("800 g", page)
        self.assertIn("2 piece", page)
        self.assertIn("97.087 ml", page)  # 100 g / 1.03, three places as in the API
        self.assertNotIn("97.0873", page)

    def test_ingredient_unit_and_weight_rules(self):  # T6-22
        url = "/admin/catalog/ingredient/add/"
        form = {"name": "Salt", "unit": "g", "weight_in_gm": "2", "cost_per_unit": "0.01"}
        response = self.client.post(url, {**form, "is_active": "on"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("One gram weighs 1 g.", str(response.context["adminform"].form.errors))

        make_item("Bread", lines=[(self.flour, "100.00")])
        response = self.client.get(f"/admin/catalog/ingredient/{self.flour.pk}/change/")
        fields = response.context["adminform"].form.fields
        self.assertNotIn("unit", fields)
        self.assertNotIn("weight_in_gm", fields)
        response = self.client.get(f"/admin/catalog/ingredient/{self.sugar.pk}/change/")
        self.assertIn("weight_in_gm", response.context["adminform"].form.fields)

    def test_restock_locks_in_id_order(self):  # T6-16
        # Named so that the list's default order (by name) is the reverse of id order.
        items = [make_item("Zebra Cake"), make_item("Apple Pie")]
        locked = []
        real = BakeryItem.objects.select_for_update

        def spy(*args, **kwargs):
            queryset = real(*args, **kwargs)
            original_get = queryset.get

            def get(*a, **kw):
                locked.append(kw["pk"])
                return original_get(*a, **kw)

            queryset.get = get
            return queryset

        with mock.patch.object(BakeryItem.objects, "select_for_update", side_effect=spy):
            self.client.post(
                "/admin/catalog/bakeryitem/",
                {"action": "restock", "_selected_action": [i.pk for i in items], "quantity": "5"},
            )
        self.assertEqual(locked, sorted(i.pk for i in items))

    def test_restock_action_adds_stock(self):  # T6-07
        item = make_item("Cupcake")
        response = self.client.post(
            "/admin/catalog/bakeryitem/",
            {
                "action": "restock",
                "_selected_action": [item.pk],
                "quantity": "10",
            },
        )
        self.assertEqual(response.status_code, 302)
        item.refresh_from_db()
        self.assertEqual(item.stock_quantity, 10)

    def test_restock_without_quantity_changes_nothing(self):
        item = make_item("Cupcake")
        self.client.post(
            "/admin/catalog/bakeryitem/",
            {"action": "restock", "_selected_action": [item.pk], "quantity": ""},
        )
        item.refresh_from_db()
        self.assertEqual(item.stock_quantity, 0)

    def test_stock_is_read_only_on_the_item_form(self):
        item = make_item("Cupcake")
        response = self.client.get(f"/admin/catalog/bakeryitem/{item.pk}/change/")
        self.assertNotIn("stock_quantity", response.context["adminform"].form.fields)

    def test_order_admin_is_read_only_and_shows_cost(self):  # T6-09
        customer = make_user("ana")
        item = make_item("Cupcake", price="30.00")  # cost price 20.00 from the factory recipe
        adjust_stock(target=item, delta=5)
        order, _ = place_order(customer, [{"bakery_item": item.pk, "quantity": 2}])
        response = self.client.get(f"/admin/orders/order/{order.pk}/change/")
        self.assertEqual(response.status_code, 200)
        page = response.content.decode()
        self.assertIn("Unit cost", page)
        self.assertIn("33.33", page)  # margin (30 - 20) / 30
        self.assertNotIn('name="_save"', page)
        self.assertEqual(self.client.get("/admin/orders/order/add/").status_code, 403)

    def test_discount_rule_window_is_validated(self):  # T6-10
        response = self.client.post(
            "/admin/discounts/discountrule/add/",
            {
                "name": "Bad",
                "discount_type": "PERCENT",
                "value": "10",
                "applies_to": "ALL",
                "min_quantity": "1",
                "min_order_total": "0",
                "priority": "0",
                "is_active": "on",
                "valid_from": "2026-12-10",
                "valid_until": "2026-12-01",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("valid_until", response.context["adminform"].form.errors)

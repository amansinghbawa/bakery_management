"""Task 06 tests for the catalog, inventory, discount, and order admins: T6-03, T6-05 to T6-10."""

from decimal import Decimal

from django.contrib import admin
from django.core.cache import cache
from django.test import TestCase

from catalog.models import BakeryItem
from catalog.tests.factories import make_ingredient, make_item, make_user
from inventory.models import InventoryMovement
from inventory.services import adjust_stock
from orders.services import place_order

ITEM_ADD = "/admin/catalog/bakeryitem/add/"


class ModelAdminTests(TestCase):
    def setUp(self):
        cache.clear()
        self.boss = make_user("boss", role="ADMIN", is_staff=True, is_superuser=True)
        self.client.force_login(self.boss)
        self.flour = make_ingredient("Flour")
        self.sugar = make_ingredient("Sugar")

    def item_form(self, lines):
        data = {
            "name": "Admin Cake",
            "category": "cakes",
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

    def test_restock_action_writes_the_ledger(self):  # T6-07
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
        movement = InventoryMovement.objects.get()
        self.assertEqual(
            (movement.reason, movement.delta, movement.actor), ("RESTOCK", Decimal("10"), self.boss)
        )

    def test_restock_without_quantity_changes_nothing(self):
        item = make_item("Cupcake")
        self.client.post(
            "/admin/catalog/bakeryitem/",
            {"action": "restock", "_selected_action": [item.pk], "quantity": ""},
        )
        self.assertFalse(InventoryMovement.objects.exists())

    def test_stock_is_read_only_on_the_item_form(self):
        item = make_item("Cupcake")
        response = self.client.get(f"/admin/catalog/bakeryitem/{item.pk}/change/")
        self.assertNotIn("stock_quantity", response.context["adminform"].form.fields)

    def test_movements_cannot_be_added_changed_or_deleted(self):  # T6-08
        item = make_item("Cupcake")
        adjust_stock(target=item, delta=1, reason="RESTOCK")
        movement = InventoryMovement.objects.get()
        base = "/admin/inventory/inventorymovement/"
        self.assertEqual(self.client.get(f"{base}add/").status_code, 403)
        self.assertEqual(
            self.client.post(f"{base}{movement.pk}/delete/", {"post": "yes"}).status_code, 403
        )
        self.client.post(f"{base}{movement.pk}/change/", {"delta": "99"})
        movement.refresh_from_db()
        self.assertEqual(movement.delta, Decimal("1"))

    def test_order_admin_is_read_only_and_shows_cost(self):  # T6-09
        customer = make_user("ana")
        item = make_item("Cupcake", price="30.00")  # cost price 20.00 from the factory recipe
        adjust_stock(target=item, delta=5, reason="RESTOCK")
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

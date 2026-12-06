"""T3-25, T3-26: product changes under concurrency (PostgreSQL only: SQLite has no row locks)."""

import time
from unittest import skipUnless

from django.db import connection
from django.test import TransactionTestCase
from rest_framework.test import APIClient

from catalog.models import BakeryItem
from catalog.tests.concurrency import InThread, ItemLockHolder
from catalog.tests.factories import make_admin, make_ingredient, make_item

ITEMS = "/api/v1/admin/bakery-items/"
SETTLE = 0.5  # seconds for the other threads to reach the lock they wait on


@skipUnless(connection.vendor == "postgresql", "row locks need PostgreSQL")
class ProductChangeConcurrencyTests(TransactionTestCase):
    def setUp(self):
        self.admin = make_admin()
        self.flour = make_ingredient("Flour")
        self.sugar = make_ingredient("Sugar")
        self.item = make_item("Cupcake", stock=10, lines=[(self.flour, "100.00")])

    def api(self, method, path, body):
        def call():
            client = APIClient()
            client.force_authenticate(self.admin)
            return getattr(client, method)(path, body, format="json")

        return InThread(call)

    def test_edit_during_a_stock_change_keeps_the_new_stock(self):  # T3-25
        url = f"{ITEMS}{self.item.pk}/"
        with ItemLockHolder(self.item.pk, stock=7):  # an order deducting 3, not yet committed
            edit = self.api("patch", url, {"name": "Renamed"})
            edit.start()
            time.sleep(SETTLE)
            self.assertTrue(edit.is_alive(), "the edit must wait for the item's row lock")
        response = edit.outcome()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["stock_quantity"], 7)
        self.item.refresh_from_db()
        self.assertEqual((self.item.name, self.item.stock_quantity), ("Renamed", 7))

    def test_recipe_replacements_take_the_item_lock_in_turn(self):  # T3-26
        # Without the lock, the second replacement deletes nothing (the first one's delete is
        # not committed yet), then inserts next to the first one's lines: a duplicate, so a 500.
        recipes = [
            {(self.flour.pk, "60.00"), (self.sugar.pk, "40.00")},
            {(self.flour.pk, "70.00"), (self.sugar.pk, "30.00")},
        ]
        url = f"{ITEMS}{self.item.pk}/recipe/"
        calls = [
            self.api("put", url, {"recipe": [{"ingredient": i, "percentage": p} for i, p in r]})
            for r in recipes
        ]
        with ItemLockHolder(self.item.pk):  # an order in progress on this item
            for call in calls:
                call.start()
            time.sleep(SETTLE)
            self.assertTrue(all(c.is_alive() for c in calls), "replacements must wait for the lock")
        self.assertEqual([c.outcome().status_code for c in calls], [200, 200])
        lines = self.item.recipe_lines.values_list("ingredient", "percentage")
        saved = {(i, str(p)) for i, p in lines}
        self.assertIn(saved, recipes)
        self.assertEqual(BakeryItem.objects.get(pk=self.item.pk).stock_quantity, 10)

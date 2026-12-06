"""T6-17, T6-18: Django Admin changes under concurrency (PostgreSQL only; SQLite has no locks)."""

import threading
import time
from unittest import skipUnless

from django.db import connection, transaction
from django.test import Client, TransactionTestCase

from catalog.models import BakeryItem
from catalog.tests.concurrency import WAIT, InThread, ItemLockHolder
from catalog.tests.factories import make_ingredient, make_item, make_user

SETTLE = 0.5  # seconds for the other thread to reach the lock it waits on


@skipUnless(connection.vendor == "postgresql", "row locks need PostgreSQL")
class AdminConcurrencyTests(TransactionTestCase):
    def setUp(self):
        self.boss = make_user("boss", role="ADMIN", is_staff=True, is_superuser=True)

    def admin_post(self, path, data):
        def call():
            client = Client()
            client.force_login(self.boss)
            return client.post(path, data)

        return InThread(call)

    def test_restock_and_an_order_on_the_same_items_do_not_deadlock(self):  # T6-17
        # The list shows items by name, the reverse of id order here. Before the fix, restock
        # locked Apple Pie (higher id) first, while the order held Zebra Cake and wanted Apple Pie.
        low, high = make_item("Zebra Cake", stock=5), make_item("Apple Pie", stock=5)
        first_locked = threading.Event()

        def order_in_progress():
            # Order placement's lock order: item ids ascending.
            with transaction.atomic():
                BakeryItem.objects.select_for_update().get(pk=low.pk)
                first_locked.set()
                time.sleep(SETTLE)  # the restock starts meanwhile
                BakeryItem.objects.select_for_update().get(pk=high.pk)
                BakeryItem.objects.filter(pk__in=[low.pk, high.pk]).update(stock_quantity=4)

        order = InThread(order_in_progress)
        order.start()
        self.assertTrue(first_locked.wait(WAIT))
        restock = self.admin_post(
            "/admin/catalog/bakeryitem/",
            {"action": "restock", "_selected_action": [low.pk, high.pk], "quantity": "10"},
        )
        restock.start()
        order.outcome()  # raises if PostgreSQL broke a deadlock by failing this transaction
        self.assertEqual(restock.outcome().status_code, 302)
        stock = dict(BakeryItem.objects.values_list("pk", "stock_quantity"))
        self.assertEqual((stock[low.pk], stock[high.pk]), (14, 14))

    def test_item_form_saved_during_a_stock_change_keeps_the_new_stock(self):  # T6-18
        flour, sugar = make_ingredient("Flour"), make_ingredient("Sugar")
        item = make_item("Cupcake", stock=10, lines=[(flour, "100.00")])
        line = item.recipe_lines.get()
        form = {
            "name": "Renamed",
            "category": str(item.category_id),
            "description": "",
            "batch_size": "500",
            "units_per_batch": "50",
            "selling_price": "30.00",
            "is_active": "on",
            "recipe_lines-TOTAL_FORMS": "2",
            "recipe_lines-INITIAL_FORMS": "1",
            "recipe_lines-MIN_NUM_FORMS": "0",
            "recipe_lines-MAX_NUM_FORMS": "1000",
            "recipe_lines-0-id": str(line.pk),
            "recipe_lines-0-bakery_item": str(item.pk),
            "recipe_lines-0-ingredient": str(flour.pk),
            "recipe_lines-0-percentage": "80.00",
            "recipe_lines-1-bakery_item": str(item.pk),
            "recipe_lines-1-ingredient": str(sugar.pk),
            "recipe_lines-1-percentage": "20.00",
        }
        with ItemLockHolder(item.pk, stock=7):  # an order deducting 3, not yet committed
            save = self.admin_post(f"/admin/catalog/bakeryitem/{item.pk}/change/", form)
            save.start()
            time.sleep(SETTLE)
            self.assertTrue(save.is_alive(), "the admin save must wait for the item's row lock")
        self.assertEqual(save.outcome().status_code, 302)
        item.refresh_from_db()
        self.assertEqual((item.name, item.stock_quantity), ("Renamed", 7))
        self.assertEqual(
            sorted(item.recipe_lines.values_list("ingredient__name", "percentage")),
            [("Flour", 80), ("Sugar", 20)],
        )

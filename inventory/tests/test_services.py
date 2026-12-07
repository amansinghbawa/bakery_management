"""T4-01 to T4-03, T4-05, T4-06: the stock service."""

import threading
from decimal import Decimal
from unittest import skipUnless

from django.core.exceptions import ValidationError
from django.db import connection
from django.test import TestCase, TransactionTestCase

from catalog.tests.factories import make_ingredient, make_item
from common.exceptions import InsufficientStock
from inventory.services import adjust_stock, deduct_stock


class AdjustStockTests(TestCase):
    def setUp(self):
        self.item = make_item("Cupcake")

    def test_restock_adds_to_the_counter(self):  # T4-01
        adjust_stock(target=self.item, delta=10)
        self.item.refresh_from_db()
        self.assertEqual(self.item.stock_quantity, 10)

    def test_going_below_zero_is_rejected(self):  # T4-02
        adjust_stock(target=self.item, delta=10)
        with self.assertRaises(InsufficientStock):
            adjust_stock(target=self.item, delta=-15)
        self.item.refresh_from_db()
        self.assertEqual(self.item.stock_quantity, 10)

    def test_zero_delta_is_rejected(self):  # T4-03
        with self.assertRaises(ValidationError):
            adjust_stock(target=self.item, delta=0)

    def test_fractional_item_delta_is_rejected(self):
        with self.assertRaises(ValidationError):
            adjust_stock(target=self.item, delta=Decimal("1.5"))

    def test_only_bakery_items_have_stock(self):
        with self.assertRaises(TypeError):
            adjust_stock(target=make_ingredient("Salt"), delta=1)

    def test_adjustments_and_deductions_combine(self):  # T4-05
        adjust_stock(target=self.item, delta=20)
        adjust_stock(target=self.item, delta=-3)
        deduct_stock(target=self.item, quantity=5)
        self.item.refresh_from_db()
        self.assertEqual(self.item.stock_quantity, 12)


@skipUnless(connection.vendor == "postgresql", "row locks need PostgreSQL")
class ConcurrentStockTests(TransactionTestCase):
    def test_two_concurrent_deductions_cannot_overshoot(self):  # T4-06
        item = make_item("Bagel")
        adjust_stock(target=item, delta=10)
        results = []

        def deduct():
            try:
                deduct_stock(target=item, quantity=6)
                results.append("ok")
            except InsufficientStock:
                results.append("rejected")
            finally:
                connection.close()

        threads = [threading.Thread(target=deduct) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        item.refresh_from_db()
        self.assertEqual(sorted(results), ["ok", "rejected"])
        self.assertEqual(item.stock_quantity, 4)

"""T4-01 to T4-06: the stock service and ledger."""

import threading
from decimal import Decimal
from unittest import skipUnless

from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.test import TestCase, TransactionTestCase

from catalog.tests.factories import make_admin, make_ingredient, make_item
from common.exceptions import InsufficientStock
from inventory.models import InventoryMovement
from inventory.services import adjust_stock, deduct_stock
from inventory.tests.helpers import assert_ledger_matches_counter


class AdjustStockTests(TestCase):
    def setUp(self):
        self.admin = make_admin()
        self.item = make_item("Cupcake")

    def test_restock_writes_one_movement_with_actor(self):  # T4-01
        adjust_stock(target=self.item, delta=10, reason="RESTOCK", actor=self.admin)
        self.item.refresh_from_db()
        self.assertEqual(self.item.stock_quantity, 10)
        movement = InventoryMovement.objects.get()
        self.assertEqual(
            (movement.reason, movement.delta, movement.actor, movement.bakery_item),
            ("RESTOCK", Decimal("10"), self.admin, self.item),
        )

    def test_going_below_zero_is_rejected_without_trace(self):  # T4-02
        adjust_stock(target=self.item, delta=10, reason="RESTOCK")
        with self.assertRaises(InsufficientStock):
            adjust_stock(target=self.item, delta=-15, reason="ADJUSTMENT")
        self.item.refresh_from_db()
        self.assertEqual(self.item.stock_quantity, 10)
        self.assertEqual(InventoryMovement.objects.count(), 1)

    def test_zero_delta_is_rejected(self):  # T4-03
        with self.assertRaises(ValidationError):
            adjust_stock(target=self.item, delta=0, reason="ADJUSTMENT")

    def test_fractional_item_delta_is_rejected(self):
        with self.assertRaises(ValidationError):
            adjust_stock(target=self.item, delta=Decimal("1.5"), reason="RESTOCK")

    def test_movement_with_two_targets_violates_constraint(self):  # T4-04
        ingredient = make_ingredient("Salt")
        with self.assertRaises(IntegrityError), transaction.atomic():
            InventoryMovement.objects.create(
                target_type="BAKERY_ITEM",
                bakery_item=self.item,
                ingredient=ingredient,
                delta=1,
                reason="RESTOCK",
            )

    def test_counter_equals_ledger_after_mixed_operations(self):  # T4-05
        ingredient = make_ingredient("Flour")
        adjust_stock(target=self.item, delta=20, reason="RESTOCK")
        adjust_stock(target=self.item, delta=-3, reason="ADJUSTMENT")
        deduct_stock(target=self.item, quantity=5)
        adjust_stock(target=ingredient, delta=Decimal("1250.500"), reason="RESTOCK")
        adjust_stock(target=ingredient, delta=Decimal("-0.250"), reason="ADJUSTMENT")
        assert_ledger_matches_counter(self, self.item)
        assert_ledger_matches_counter(self, ingredient)
        self.item.refresh_from_db()
        self.assertEqual(self.item.stock_quantity, 12)

    def test_movements_are_append_only(self):
        adjust_stock(target=self.item, delta=1, reason="RESTOCK")
        movement = InventoryMovement.objects.get()
        with self.assertRaises(ValueError):
            movement.save()
        with self.assertRaises(ValueError):
            movement.delete()


@skipUnless(connection.vendor == "postgresql", "row locks need PostgreSQL")
class ConcurrentStockTests(TransactionTestCase):
    def test_two_concurrent_deductions_cannot_overshoot(self):  # T4-06
        item = make_item("Bagel")
        adjust_stock(target=item, delta=10, reason="RESTOCK")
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

"""Order placement service: T5-12 to T5-15, T5-18, T5-22 to T5-24, T5-32, T5-34, T5-37 to T5-39."""

import threading
import time
from datetime import datetime
from decimal import Decimal
from unittest import skipUnless
from zoneinfo import ZoneInfo

import time_machine
from django.core.exceptions import ValidationError
from django.db import connection
from django.db.models import ProtectedError
from django.test import TestCase, TransactionTestCase

from catalog.tests.concurrency import InThread, ItemLockHolder
from catalog.tests.factories import make_ingredient, make_item, make_user
from common.exceptions import InsufficientStock
from discounts.models import DiscountRule
from inventory.services import adjust_stock
from orders.models import Order
from orders.services import place_order

D = Decimal
IST = ZoneInfo("Asia/Kolkata")


def stocked(name, price, stock, **kw):
    item = make_item(name, price=price, **kw)
    adjust_stock(target=item, delta=stock)
    return item


class PlaceOrderTests(TestCase):
    def setUp(self):
        self.customer = make_user("ana")
        self.cupcake = stocked("Cupcake", "45.00", 20, category="cakes")
        self.croissant = stocked("Croissant", "60.00", 10, category="pastry")

    def order(self, *pairs, key=None):
        return place_order(
            self.customer, [{"bakery_item": i.pk, "quantity": q} for i, q in pairs], key
        )

    def test_totals_match_hand_calculation(self):  # T5-12
        DiscountRule.objects.create(
            name="Cupcake 10%",
            discount_type="PERCENT",
            value=D("10"),
            applies_to="ITEM",
            bakery_item=self.cupcake,
        )
        order, created = self.order((self.croissant, 3), (self.cupcake, 6))
        # Cupcake 6 x 45 = 270 - 27; croissant 3 x 60 = 180. 450 - 27 = 423.
        self.assertTrue(created)
        self.assertEqual(
            (order.subtotal, order.discount_total, order.grand_total),
            (D("450.00"), D("27.00"), D("423.00")),
        )
        cupcake_line = order.lines.get(bakery_item=self.cupcake)
        self.assertEqual(
            (cupcake_line.line_discount, cupcake_line.rule_name), (D("27.00"), "Cupcake 10%")
        )

    def test_stock_deducted_for_every_line(self):  # T5-13
        self.order((self.cupcake, 6), (self.croissant, 3))
        self.cupcake.refresh_from_db()
        self.croissant.refresh_from_db()
        self.assertEqual((self.cupcake.stock_quantity, self.croissant.stock_quantity), (14, 7))

    def test_one_short_line_rejects_the_whole_order(self):  # T5-14
        bread = stocked("Bread", "80.00", 1)
        with self.assertRaises(InsufficientStock) as ctx:
            self.order((self.cupcake, 2), (self.croissant, 2), (bread, 5))
        self.assertEqual(
            ctx.exception.details["lines"],
            [{"bakery_item": bread.pk, "requested": 5, "available": 1}],
        )
        self.assertFalse(Order.objects.exists())
        for item, expected in ((self.cupcake, 20), (self.croissant, 10), (bread, 1)):
            item.refresh_from_db()
            self.assertEqual(item.stock_quantity, expected)

    def test_inactive_item_is_rejected(self):  # T5-15
        self.cupcake.is_active = False
        self.cupcake.save()
        with self.assertRaises(ValidationError):
            self.order((self.cupcake, 1))
        self.assertFalse(Order.objects.exists())

    def test_duplicate_items_are_merged(self):  # T5-18
        order, _ = self.order((self.croissant, 6), (self.croissant, 4))
        self.assertEqual(list(order.lines.values_list("quantity", flat=True)), [10])
        with self.assertRaises(InsufficientStock):
            self.order((self.croissant, 1))  # stock is now 0

    def test_expired_key_can_be_reused(self):  # T5-22
        with time_machine.travel(datetime(2026, 12, 1, 10, 0, tzinfo=IST), tick=False):
            old, _ = self.order((self.cupcake, 1), key="key-1")
        with time_machine.travel(datetime(2026, 12, 2, 11, 0, tzinfo=IST), tick=False):
            new, created = self.order((self.cupcake, 1), key="key-1")
            self.assertTrue(created)
            self.assertNotEqual(old.pk, new.pk)
            old.refresh_from_db()
            self.assertIsNone(old.idempotency_key)  # freed for reuse, order kept
        self.assertEqual(Order.objects.count(), 2)

    def test_cost_snapshot_does_not_change(self):  # T5-24
        flour = make_ingredient("Flour", cost="0.1000")
        bun = make_item("Bun", price="10.00", lines=[(flour, "100.00")], batch_size="100", units=10)
        adjust_stock(target=bun, delta=5)
        order, _ = self.order((bun, 2))
        flour.cost_per_unit = D("0.5000")
        flour.save()
        line = order.lines.get()
        line.refresh_from_db()
        self.assertEqual((line.unit_cost, line.line_cost), (D("1.00"), D("2.00")))
        bun.refresh_from_db()
        self.assertEqual(bun.cost_price, D("5.00"))

    def test_rule_ending_today_uses_business_timezone(self):  # T5-32
        DiscountRule.objects.create(
            name="Ends 5 Dec",
            discount_type="PERCENT",
            value=D("10"),
            valid_until=datetime(2026, 12, 5).date(),
        )
        with time_machine.travel(datetime(2026, 12, 5, 23, 30, tzinfo=IST), tick=False):
            late, _ = self.order((self.cupcake, 1))
        with time_machine.travel(datetime(2026, 12, 6, 0, 30, tzinfo=IST), tick=False):
            next_day, _ = self.order((self.cupcake, 1))
        self.assertEqual((late.discount_total, next_day.discount_total), (D("4.50"), D("0.00")))

    def test_sold_item_cannot_be_deleted(self):  # T5-34
        self.order((self.cupcake, 1))
        with self.assertRaises(ProtectedError):
            self.cupcake.delete()

    def test_margin_is_on_the_discounted_total(self):  # T5-37
        DiscountRule.objects.create(
            name="Cupcake 10%",
            discount_type="PERCENT",
            value=D("10"),
            applies_to="ITEM",
            bakery_item=self.cupcake,
        )
        order, _ = self.order((self.cupcake, 6), (self.croissant, 3))
        cupcake = order.lines.get(bakery_item=self.cupcake)
        croissant = order.lines.get(bakery_item=self.croissant)
        # Unit cost 20.00. Cupcake: paid 243.00 for cost 120.00, so (243 - 120) / 243 = 50.62%,
        # not the 55.56% that list price 45.00 would give. Croissant has no discount: 66.67%.
        self.assertEqual((cupcake.line_total, cupcake.line_cost), (D("243.00"), D("120.00")))
        self.assertEqual(cupcake.margin_percent, D("50.62"))
        self.assertEqual(croissant.margin_percent, D("66.67"))
        # Order: paid 423.00 for cost 180.00.
        self.assertEqual(order.margin_percent, D("57.45"))

    def test_margin_of_a_free_line_is_empty(self):  # T5-38
        DiscountRule.objects.create(
            name="Free cupcake",
            discount_type="FIXED",
            value=D("45.00"),
            applies_to="ITEM",
            bakery_item=self.cupcake,
        )
        order, _ = self.order((self.cupcake, 2))
        line = order.lines.get()
        self.assertEqual((line.line_total, line.line_cost), (D("0.00"), D("40.00")))
        self.assertIsNone(line.margin_percent)
        self.assertIsNone(order.margin_percent)


@skipUnless(connection.vendor == "postgresql", "row locks need PostgreSQL")
class ParallelReplayTests(TransactionTestCase):
    def test_two_identical_requests_create_one_order(self):  # T5-23
        customer = make_user("ana")
        item = stocked("Cupcake", "45.00", 20)
        results = []

        def run():
            try:
                results.append(
                    place_order(customer, [{"bakery_item": item.pk, "quantity": 2}], "same-key")[
                        0
                    ].pk
                )
            finally:
                connection.close()

        threads = [threading.Thread(target=run) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(len(set(results)), 1)
        item.refresh_from_db()
        self.assertEqual(item.stock_quantity, 18)

    def test_same_key_waits_for_the_first_request_and_replays_it(self):  # T5-39
        # Stock for one order only. Before the fix, the second request passed the replay check,
        # waited for the stock lock, and then failed the stock check with 409 insufficient_stock.
        customer = make_user("bob")
        item = stocked("Eclair", "50.00", 2)
        body = [{"bakery_item": item.pk, "quantity": 2}]
        calls = [InThread(lambda: place_order(customer, body, "last-two")) for _ in range(2)]
        with ItemLockHolder(item.pk):  # a restock or another order in progress on this item
            for call in calls:
                call.start()
            time.sleep(0.5)  # both requests are past the replay check and waiting
        results = [call.outcome() for call in calls]
        self.assertEqual(sorted(created for _, created in results), [False, True])
        self.assertEqual(len({order.pk for order, _ in results}), 1)
        item.refresh_from_db()
        self.assertEqual(item.stock_quantity, 0)

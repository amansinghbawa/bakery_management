"""Task 10: bill PDF by email. T10-01 to T10-09."""

from decimal import Decimal
from smtplib import SMTPException
from unittest import mock

from celery.exceptions import Retry
from django.core import mail
from django.test import TestCase

from catalog.tests.factories import make_ingredient, make_item, make_user
from common.exceptions import InsufficientStock
from discounts.models import DiscountRule
from inventory.services import adjust_stock
from orders.bills import build_bill
from orders.models import Order
from orders.pdf import render_bill_pdf
from orders.services import place_order
from orders.tasks import send_bill_email


def stocked(name, price, stock, cost="1.2345"):
    # Ingredient cost 1.2345 x 500 / 50 gives a unit cost of 12.35, a value no bill field uses.
    item = make_item(name, price=price, lines=[(make_ingredient(f"{name} base", cost), "100.00")])
    adjust_stock(target=item, delta=stock)
    return item


class BillEmailTestBase(TestCase):
    def setUp(self):
        self.customer = make_user("ana")
        self.cupcake = stocked("Cupcake", "45.00", 20)
        self.croissant = stocked("Croissant", "60.00", 10)
        DiscountRule.objects.create(
            name="Cupcake 10%",
            discount_type="PERCENT",
            value=Decimal("10"),
            applies_to="ITEM",
            bakery_item=self.cupcake,
        )

    def place(self, *pairs, key=None):
        items = [{"bakery_item": i.pk, "quantity": q} for i, q in pairs]
        return place_order(self.customer, items, key)


class BillPdfTests(BillEmailTestBase):
    def setUp(self):
        super().setUp()
        order, _ = self.place((self.cupcake, 6), (self.croissant, 3))
        self.order = order
        self.pdf = render_bill_pdf(build_bill(order))

    def test_pdf_has_order_lines_and_totals(self):  # T10-01
        self.assertTrue(self.pdf.startswith(b"%PDF-"))
        for text in (
            f"order #{self.order.pk}",
            "Cupcake",
            "Croissant",
            "27.00",  # cupcake discount
            "450.00",  # subtotal
            "423.00",  # grand total
            "Cupcake 10%",
            "Asia/Kolkata",  # placed time in the business timezone
        ):
            with self.subTest(text=text):
                self.assertIn(text.encode(), self.pdf)

    def test_pdf_has_no_cost_data(self):  # T10-02
        line = self.order.lines.get(bakery_item=self.cupcake)
        self.assertEqual(line.unit_cost, Decimal("12.35"))
        for text in (str(line.unit_cost), str(line.line_cost), "cost", "margin"):
            with self.subTest(text=text):
                self.assertNotIn(text.encode(), self.pdf.lower())


@mock.patch("orders.services.send_bill_email.delay")
class BillEmailQueueTests(BillEmailTestBase):
    def test_new_order_queues_one_email_after_commit(self, delay):  # T10-03
        with self.captureOnCommitCallbacks(execute=False) as callbacks:
            order, created = self.place((self.cupcake, 1))
        self.assertTrue(created)
        delay.assert_not_called()  # nothing is queued before the commit
        self.assertEqual(len(callbacks), 1)
        callbacks[0]()
        delay.assert_called_once_with(order.pk)

    def test_idempotent_replay_queues_nothing(self, delay):  # T10-04
        with self.captureOnCommitCallbacks(execute=True):
            self.place((self.cupcake, 1), key="k-1")
        with self.captureOnCommitCallbacks(execute=True):
            _, created = self.place((self.cupcake, 1), key="k-1")
        self.assertFalse(created)
        self.assertEqual(delay.call_count, 1)

    def test_rejected_order_queues_nothing(self, delay):  # T10-05
        with self.captureOnCommitCallbacks(execute=True), self.assertRaises(InsufficientStock):
            self.place((self.cupcake, 25))  # stock is 20
        delay.assert_not_called()


class SendBillEmailTaskTests(BillEmailTestBase):
    def setUp(self):
        super().setUp()
        self.order, _ = self.place((self.cupcake, 6), (self.croissant, 3))

    def test_sends_the_pdf_to_the_customer(self):  # T10-06
        send_bill_email(self.order.pk)
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["ana@example.com"])
        self.assertIn(f"#{self.order.pk}", message.subject)
        self.assertIn("423.00", message.body)
        (name, content, mimetype) = message.attachments[0]
        self.assertEqual((name, mimetype), (f"bill-{self.order.pk}.pdf", "application/pdf"))
        self.assertTrue(content.startswith(b"%PDF-"))
        self.order.refresh_from_db()
        self.assertIsNotNone(self.order.bill_emailed_at)

    def test_second_run_sends_nothing(self):  # T10-07
        send_bill_email(self.order.pk)
        send_bill_email(self.order.pk)
        self.assertEqual(len(mail.outbox), 1)

    def test_missing_order_is_skipped(self):  # T10-08
        with self.assertLogs("orders.tasks", level="WARNING"):
            send_bill_email(999999)
        self.assertEqual(mail.outbox, [])

    def test_mail_error_retries_and_leaves_the_order_unmarked(self):  # T10-09
        with (
            mock.patch("orders.tasks.EmailMessage.send", side_effect=SMTPException("down")),
            self.assertRaises(Retry),
        ):
            send_bill_email.apply(args=[self.order.pk])
        self.order.refresh_from_db()
        self.assertIsNone(self.order.bill_emailed_at)
        self.assertFalse(Order.objects.filter(bill_emailed_at__isnull=False).exists())

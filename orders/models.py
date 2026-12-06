"""Orders with price, discount, and cost snapshots (design.md sections 3 and 9)."""

from django.conf import settings
from django.db import models
from django.db.models import Q

MONEY = {"max_digits": 12, "decimal_places": 2}


class Order(models.Model):
    class Status(models.TextChoices):
        PLACED = "PLACED", "Placed"
        CANCELLED = "CANCELLED", "Cancelled"  # reserved for a cancel feature

    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="orders"
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PLACED)
    # Honoured for IDEMPOTENCY_WINDOW_HOURS. An expired key is cleared when it is reused.
    idempotency_key = models.CharField(max_length=64, null=True, blank=True)
    request_hash = models.CharField(max_length=64, null=True, blank=True)
    subtotal = models.DecimalField(**MONEY)
    discount_total = models.DecimalField(**MONEY)
    grand_total = models.DecimalField(**MONEY)
    total_cost = models.DecimalField(**MONEY)
    created_at = models.DateTimeField(auto_now_add=True)
    # Set by orders.tasks.send_bill_email after the bill PDF is sent, so a retry does not resend.
    bill_emailed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["customer", "idempotency_key"],
                condition=Q(idempotency_key__isnull=False),
                name="order_unique_idempotency_key",
            ),
        ]
        indexes = [models.Index(fields=["customer", "-created_at"], name="order_customer_time")]

    def __str__(self):
        return f"Order {self.pk}"


class OrderLine(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="lines")
    # PROTECT: a sold item cannot be deleted, so bills and reports stay complete.
    bakery_item = models.ForeignKey(
        "catalog.BakeryItem", on_delete=models.PROTECT, related_name="order_lines"
    )
    item_name = models.CharField(max_length=100)  # snapshot
    quantity = models.PositiveSmallIntegerField()
    unit_price = models.DecimalField(**MONEY)  # snapshot of selling_price
    line_discount = models.DecimalField(**MONEY)
    rule_name = models.CharField(max_length=100, blank=True)  # snapshot
    line_total = models.DecimalField(**MONEY)
    unit_cost = models.DecimalField(**MONEY)  # snapshot of cost_price; admin only
    line_cost = models.DecimalField(**MONEY)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gte=1, quantity__lte=100), name="line_quantity_range"
            ),
            models.CheckConstraint(
                condition=Q(unit_cost__gte=0, line_cost__gte=0), name="line_cost_non_negative"
            ),
        ]
        indexes = [models.Index(fields=["bakery_item"], name="line_item")]

    @property
    def gross(self):
        return self.unit_price * self.quantity

    @property
    def margin_percent(self):
        from catalog.costing import margin_percent

        return margin_percent(self.unit_price, self.unit_cost)

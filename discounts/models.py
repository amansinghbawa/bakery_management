from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models

from common.models import TimeStampedModel
from discounts.validators import validate_rule


class DiscountRule(TimeStampedModel):
    class Type(models.TextChoices):
        PERCENT = "PERCENT", "Percent"
        FIXED = "FIXED", "Fixed amount per unit"

    class Target(models.TextChoices):
        ALL = "ALL", "All items"
        CATEGORY = "CATEGORY", "Category"
        ITEM = "ITEM", "Bakery item"

    name = models.CharField(max_length=100)
    discount_type = models.CharField(max_length=8, choices=Type.choices)
    value = models.DecimalField(max_digits=10, decimal_places=2)
    applies_to = models.CharField(max_length=8, choices=Target.choices, default=Target.ALL)
    category = models.ForeignKey(
        "catalog.Category",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="discount_rules",
    )
    bakery_item = models.ForeignKey(
        "catalog.BakeryItem",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="discount_rules",
    )
    min_quantity = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    min_order_total = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0"), validators=[MinValueValidator(0)]
    )
    valid_from = models.DateField(null=True, blank=True)
    valid_until = models.DateField(null=True, blank=True)
    priority = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["-priority", "id"]
        indexes = [
            models.Index(
                fields=["is_active", "valid_from", "valid_until"], name="rule_active_window"
            )
        ]
        constraints = [
            models.CheckConstraint(condition=models.Q(value__gt=0), name="rule_value_positive"),
        ]

    def __str__(self):
        return self.name

    def clean(self):
        validate_rule(
            {
                "value": self.value,
                "discount_type": self.discount_type,
                "applies_to": self.applies_to,
                "category": self.category_id,
                "bakery_item": self.bakery_item_id,
                "valid_from": self.valid_from,
                "valid_until": self.valid_until,
            }
        )

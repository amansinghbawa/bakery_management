"""Append-only stock ledger (design.md sections 3 and 10)."""

from django.conf import settings
from django.db import models
from django.db.models import Q


class InventoryMovement(models.Model):
    class TargetType(models.TextChoices):
        BAKERY_ITEM = "BAKERY_ITEM", "Bakery item"
        INGREDIENT = "INGREDIENT", "Ingredient"

    class Reason(models.TextChoices):
        RESTOCK = "RESTOCK", "Restock"
        ADJUSTMENT = "ADJUSTMENT", "Adjustment"
        ORDER = "ORDER", "Order"
        CANCEL_REVERSAL = "CANCEL_REVERSAL", "Cancel reversal"  # reserved for a cancel feature

    target_type = models.CharField(max_length=12, choices=TargetType.choices)
    bakery_item = models.ForeignKey(
        "catalog.BakeryItem",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="movements",
    )
    ingredient = models.ForeignKey(
        "catalog.Ingredient",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="movements",
    )
    delta = models.DecimalField(max_digits=14, decimal_places=3)
    reason = models.CharField(max_length=16, choices=Reason.choices)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="inventory_movements",
    )
    order = models.ForeignKey(
        "orders.Order", null=True, blank=True, on_delete=models.PROTECT, related_name="movements"
    )
    note = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(target_type="BAKERY_ITEM", bakery_item__isnull=False, ingredient__isnull=True)
                    | Q(
                        target_type="INGREDIENT", ingredient__isnull=False, bakery_item__isnull=True
                    )
                ),
                name="movement_exactly_one_target",
            ),
            models.CheckConstraint(condition=~Q(delta=0), name="movement_delta_non_zero"),
        ]
        indexes = [
            models.Index(fields=["bakery_item", "created_at"], name="movement_item_time"),
            models.Index(fields=["ingredient", "created_at"], name="movement_ingredient_time"),
        ]

    def __str__(self):
        target = self.bakery_item or self.ingredient
        return f"{self.reason} {self.delta:+} {target}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("Inventory movements are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Inventory movements are append-only.")

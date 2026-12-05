"""The only module that writes stock_quantity (design.md section 10).

Every change locks the row, checks the result is not below zero, updates the counter, and writes
one ledger row, all in one transaction. Invariant: stock_quantity == sum of the target's deltas.
"""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction

from catalog.models import BakeryItem, Ingredient
from common.exceptions import InsufficientStock
from inventory.models import InventoryMovement

Reason = InventoryMovement.Reason
ADMIN_REASONS = {Reason.RESTOCK, Reason.ADJUSTMENT}


def _target_fields(obj):
    if isinstance(obj, BakeryItem):
        return {"target_type": InventoryMovement.TargetType.BAKERY_ITEM, "bakery_item": obj}
    if isinstance(obj, Ingredient):
        return {"target_type": InventoryMovement.TargetType.INGREDIENT, "ingredient": obj}
    raise TypeError(f"Stock cannot be adjusted on {type(obj).__name__}.")


def adjust_stock(*, target, delta, reason, actor=None, note="", **ledger_fields):
    """Change stock for a BakeryItem or Ingredient and write the ledger row. Returns the target.

    ledger_fields carries extra movement columns (task 05 passes the order).
    """
    delta = Decimal(delta)
    if delta == 0:
        raise ValidationError({"delta": "Delta must be non-zero."})
    if isinstance(target, BakeryItem) and delta != delta.to_integral_value():
        raise ValidationError({"delta": "Bakery item stock changes must be whole units."})
    with transaction.atomic():
        obj = type(target).objects.select_for_update().get(pk=target.pk)
        new_value = obj.stock_quantity + (int(delta) if isinstance(obj, BakeryItem) else delta)
        if new_value < 0:
            raise InsufficientStock(
                f"Not enough stock for {obj}.",
                details={"available": str(obj.stock_quantity), "requested": str(-delta)},
            )
        obj.stock_quantity = new_value
        obj.save(update_fields=["stock_quantity", "updated_at"])
        InventoryMovement.objects.create(
            delta=delta,
            reason=reason,
            actor=actor,
            note=note,
            **_target_fields(obj),
            **ledger_fields,
        )
    target.stock_quantity = obj.stock_quantity
    return obj


def deduct_stock(*, target, quantity, actor=None, **ledger_fields):
    """Remove sold stock. Same locking path as adjust_stock. Used by order placement (task 05)."""
    return adjust_stock(
        target=target, delta=-Decimal(quantity), reason=Reason.ORDER, actor=actor, **ledger_fields
    )

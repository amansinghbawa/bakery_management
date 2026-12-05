"""The only module that writes BakeryItem.stock_quantity.

Every change locks the row, checks the result is not below zero, and updates the counter, all in
one transaction.
"""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction

from catalog.models import BakeryItem
from common.exceptions import InsufficientStock


def adjust_stock(*, target, delta):
    """Add delta (whole units, non-zero, may be negative) to a BakeryItem's stock.

    Returns the updated item. Raises InsufficientStock (409) if the result would be below zero.
    """
    if not isinstance(target, BakeryItem):
        raise TypeError(f"Stock cannot be adjusted on {type(target).__name__}.")
    delta = Decimal(delta)
    if delta == 0:
        raise ValidationError({"delta": "Delta must be non-zero."})
    if delta != delta.to_integral_value():
        raise ValidationError({"delta": "Bakery item stock changes must be whole units."})
    delta = int(delta)
    with transaction.atomic():
        obj = BakeryItem.objects.select_for_update().get(pk=target.pk)
        new_value = obj.stock_quantity + delta
        if new_value < 0:
            raise InsufficientStock(
                f"Not enough stock for {obj}.",
                details={"available": str(obj.stock_quantity), "requested": str(-delta)},
            )
        obj.stock_quantity = new_value
        obj.save(update_fields=["stock_quantity", "updated_at"])
    target.stock_quantity = obj.stock_quantity
    return obj


def deduct_stock(*, target, quantity):
    """Remove sold stock. Same locking path as adjust_stock. Used by order placement."""
    return adjust_stock(target=target, delta=-Decimal(quantity))

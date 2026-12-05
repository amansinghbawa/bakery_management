"""Pure costing functions (design.md section 7). No ORM, no floats."""

from decimal import Decimal

from common.decimals import quantize_money

HUNDRED = Decimal("100")


def batch_cost(lines, batch_size: Decimal) -> Decimal:
    """lines: iterable of (cost_per_unit, percentage). Returns the unrounded cost of one batch."""
    total = Decimal("0")
    for cost_per_unit, percentage in lines:
        # Decimal only: mixing in a float raises TypeError, so money never passes through binary.
        total += cost_per_unit * (percentage / HUNDRED) * batch_size
    return total


def cost_price(lines, batch_size: Decimal, units_per_batch: int) -> Decimal:
    """Cost of one unit, rounded half up to two places. Rounds once, at the end."""
    return quantize_money(batch_cost(lines, batch_size) / units_per_batch)


def margin_percent(selling_price: Decimal, cost: Decimal) -> Decimal:
    if selling_price == 0:
        return Decimal("0")
    return quantize_money((selling_price - cost) / selling_price * HUNDRED)

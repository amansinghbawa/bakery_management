"""Pure costing functions (design.md section 7). No ORM, no floats.

A recipe line is a percentage of the batch, and the batch size is a weight in grams. Each
ingredient states the weight of one of its units in grams (1 for g), so a line's weight converts
to an amount in the ingredient's own unit, and the amount is what its cost per unit applies to.
"""

from decimal import ROUND_HALF_UP, Decimal

from common.decimals import quantize_money

HUNDRED = Decimal("100")
PIECE = "piece"
PERCENT = Decimal("0.01")


def line_weight(percentage: Decimal, batch_size: Decimal) -> Decimal:
    """Grams of the ingredient in one batch."""
    return batch_size * percentage / HUNDRED


def line_amount(percentage, batch_size, weight_in_gm, unit) -> Decimal:
    """Amount in the ingredient's unit: grams, millilitres, or a whole number of pieces.

    Piece lines are validated to be whole within the rounding of a percentage
    (catalog.validators.validate_whole_pieces), so rounding here only removes that rounding.
    """
    amount = line_weight(percentage, batch_size) / weight_in_gm
    if unit == PIECE:
        return amount.to_integral_value(rounding=ROUND_HALF_UP)
    return amount


def batch_cost(lines) -> Decimal:
    """lines: iterable of (cost_per_unit, amount in the ingredient's unit). Unrounded."""
    total = Decimal("0")
    for cost_per_unit, amount in lines:
        # Decimal only: mixing in a float raises TypeError, so money never passes through binary.
        total += cost_per_unit * amount
    return total


def cost_price(lines, units_per_batch: int) -> Decimal:
    """Cost of one unit, rounded half up to two places. Rounds once, at the end."""
    return quantize_money(batch_cost(lines) / units_per_batch)


def piece_percentage(pieces: int, batch_size: Decimal, weight_in_gm: Decimal) -> Decimal:
    """The percentage, to two places, that puts a whole number of pieces in the batch."""
    exact = Decimal(pieces) * weight_in_gm / batch_size * HUNDRED
    return exact.quantize(PERCENT, rounding=ROUND_HALF_UP)


MAX_PIECE_CHOICES = 100


def piece_percentages(batch_size: Decimal, weight_in_gm: Decimal) -> list[tuple[int, Decimal]]:
    """(pieces, percentage) for each whole count that fits in the batch, at most 100 of them:
    the choices the admin offers for a piece line (static/catalog/js/recipe_pieces.js)."""
    choices = []
    for pieces in range(1, MAX_PIECE_CHOICES + 1):
        pct = piece_percentage(pieces, batch_size, weight_in_gm)
        if pct > HUNDRED:
            break
        choices.append((pieces, pct))
    return choices


def margin_percent(selling_price: Decimal, cost: Decimal) -> Decimal:
    if selling_price == 0:
        return Decimal("0")
    return quantize_money((selling_price - cost) / selling_price * HUNDRED)

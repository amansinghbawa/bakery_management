from decimal import ROUND_HALF_UP, Decimal

MONEY_PLACES = Decimal("0.01")


def quantize_money(value: Decimal) -> Decimal:
    """Round to two places, half up. Floats are rejected so money never passes through binary."""
    if isinstance(value, float):
        raise TypeError("Money must be Decimal, not float.")
    return Decimal(value).quantize(MONEY_PLACES, rounding=ROUND_HALF_UP)

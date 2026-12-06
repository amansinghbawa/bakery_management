"""Pure discount engine (design.md section 8). No ORM, no settings, no floats."""

from dataclasses import dataclass
from decimal import Decimal

from common.decimals import quantize_money

HUNDRED = Decimal("100")
ZERO = Decimal("0")


@dataclass(frozen=True)
class LineInput:
    index: int  # position in the request, so results map back
    bakery_item_id: int
    category_id: int
    unit_price: Decimal
    quantity: int


@dataclass(frozen=True)
class RuleInput:
    id: int
    priority: int
    discount_type: str  # "PERCENT" | "FIXED"
    value: Decimal
    applies_to: str  # "ALL" | "CATEGORY" | "ITEM"
    category_id: int | None
    bakery_item_id: int | None
    min_quantity: int
    min_order_total: Decimal
    valid_on: bool  # computed by the caller in BUSINESS_TIMEZONE


@dataclass(frozen=True)
class LineDiscount:
    index: int
    rule_id: int | None
    amount: Decimal  # total discount for the line, quantized


def _targets(rule, line) -> bool:
    if rule.applies_to == "ALL":
        return True
    if rule.applies_to == "CATEGORY":
        return rule.category_id is not None and rule.category_id == line.category_id
    if rule.applies_to == "ITEM":
        return rule.bakery_item_id == line.bakery_item_id
    return False


def _amount(rule, line) -> Decimal:
    gross = line.unit_price * line.quantity
    if rule.discount_type == "PERCENT":
        amount = gross * rule.value / HUNDRED
    else:  # FIXED, per unit, never more than the unit price
        amount = min(rule.value, line.unit_price) * line.quantity
    return quantize_money(max(ZERO, min(amount, gross)))


def compute_discounts(lines, rules, order_subtotal: Decimal) -> list[LineDiscount]:
    """One discount per line.

    1. Only rules with valid_on=True count.
    2. A rule matches a line when its target matches and quantity >= min_quantity.
    3. min_order_total is compared with the subtotal before any discount.
    4. Highest priority wins; ties go to the lower id.
    5. PERCENT: gross x value / 100. FIXED: min(value, unit price) x quantity.
    6. Capped at the line gross, rounded half up to two places.
    """
    candidates = sorted(
        (r for r in rules if r.valid_on and order_subtotal >= r.min_order_total),
        key=lambda r: (-r.priority, r.id),
    )
    results = []
    for line in lines:
        rule = next(
            (r for r in candidates if _targets(r, line) and line.quantity >= r.min_quantity), None
        )
        amount = _amount(rule, line) if rule else ZERO.quantize(Decimal("0.01"))
        results.append(LineDiscount(line.index, rule.id if rule else None, amount))
    return results

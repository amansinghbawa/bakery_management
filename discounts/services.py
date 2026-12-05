from discounts.dates import is_valid_on
from discounts.engine import RuleInput
from discounts.models import DiscountRule


def rule_inputs(today):
    """Active rules as engine inputs, with valid_on computed for today's business date."""
    return [
        RuleInput(
            id=r.pk,
            priority=r.priority,
            discount_type=r.discount_type,
            value=r.value,
            applies_to=r.applies_to,
            category=r.category or None,
            bakery_item_id=r.bakery_item_id,
            min_quantity=r.min_quantity,
            min_order_total=r.min_order_total,
            valid_on=is_valid_on(r, today),
        )
        for r in DiscountRule.objects.filter(is_active=True)
    ]

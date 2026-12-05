"""Rule checks shared by the API serializer and the Django Admin form."""

from decimal import Decimal

from django.core.exceptions import ValidationError


def validate_rule(data):
    """data: dict of rule fields. Raises ValidationError with field errors."""
    errors = {}
    value = data.get("value")
    if value is not None and value <= 0:
        errors["value"] = "Value must be above 0."
    if data.get("discount_type") == "PERCENT" and value is not None and value > Decimal("100"):
        errors["value"] = "A percentage discount cannot exceed 100."
    applies_to = data.get("applies_to")
    if applies_to == "CATEGORY" and not data.get("category"):
        errors["category"] = "Category is required for a category rule."
    if applies_to == "ITEM" and not data.get("bakery_item"):
        errors["bakery_item"] = "Bakery item is required for an item rule."
    valid_from, valid_until = data.get("valid_from"), data.get("valid_until")
    if valid_from and valid_until and valid_until < valid_from:
        errors["valid_until"] = "valid_until cannot be before valid_from."
    if errors:
        raise ValidationError(errors)

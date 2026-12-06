"""One recipe validator, shared by the API serializer and the Django Admin formset (design.md 7)."""

from decimal import Decimal

from django.core.exceptions import ValidationError

RECIPE_TOTAL = Decimal("100.00")
TWO_PLACES = -2


def validate_recipe_percentages(lines):
    """lines: list of (ingredient_id, percentage). Raises ValidationError on the first problem."""
    if not lines:
        raise ValidationError({"recipe": "A recipe needs at least one ingredient."})
    seen = set()
    for ingredient_id, pct in lines:
        pct = Decimal(pct)
        if pct <= 0 or pct > 100:
            raise ValidationError({"recipe": "Each percentage must be above 0 and at most 100."})
        if pct.as_tuple().exponent < TWO_PLACES:
            raise ValidationError({"recipe": "Percentages can have at most two decimal places."})
        if ingredient_id in seen:
            raise ValidationError({"recipe": f"Ingredient {ingredient_id} appears more than once."})
        seen.add(ingredient_id)
    total = sum((Decimal(pct) for _, pct in lines), Decimal("0"))
    if total != RECIPE_TOTAL:
        raise ValidationError({"recipe": f"Percentages must total 100.00 (got {total})."})


def validate_active_ingredients(ingredients):
    """A deactivated ingredient is no longer stocked, so a recipe saved now cannot use it."""
    inactive = sorted(ingredient.name for ingredient in ingredients if not ingredient.is_active)
    if inactive:
        names = ", ".join(inactive)
        raise ValidationError({"recipe": f"Inactive ingredients cannot be used: {names}."})

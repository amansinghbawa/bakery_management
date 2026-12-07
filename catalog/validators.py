"""Recipe and ingredient validators, shared by the API and the Django Admin (design.md 7)."""

from decimal import Decimal

from django.core.exceptions import ValidationError

from catalog.costing import line_weight, piece_percentage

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


GRAM = "g"
NEAREST = 3  # piece percentages suggested on each side of the one given


def validate_weight_in_gm(unit, weight_in_gm):
    """Every unit converts to grams. A gram weighs 1 g; ml and pieces state their own weight."""
    if weight_in_gm is None or weight_in_gm <= 0:
        raise ValidationError({"weight_in_gm": "The weight of one unit must be above 0 g."})
    if unit == GRAM and weight_in_gm != 1:
        raise ValidationError({"weight_in_gm": "One gram weighs 1 g."})


def validate_whole_pieces(batch_size, lines):
    """lines: (name, weight_in_gm, percentage) for the recipe's piece ingredients.

    A piece line must put a whole number of pieces in the batch. A two-place percentage rarely
    hits it exactly, so the line is accepted when it is the rounded value of a whole count.
    The error names the nearest percentages that work.
    """
    for name, weight_in_gm, pct in lines:
        pct = Decimal(pct)
        pieces = int((line_weight(pct, batch_size) / weight_in_gm).to_integral_value())
        if pieces >= 1 and piece_percentage(pieces, batch_size, weight_in_gm) == pct:
            continue
        exact = line_weight(pct, batch_size) / weight_in_gm
        nearest = max(1, int(exact.to_integral_value()))
        near = [
            (n, p)
            for n in range(max(1, nearest - NEAREST), nearest + NEAREST + 1)
            if (p := piece_percentage(n, batch_size, weight_in_gm)) <= 100
        ]
        options = ", ".join(f"{p}% ({n})" for n, p in near) or "none: one piece is above 100%"
        raise ValidationError(
            {
                "recipe": f"{name}: {pct}% is {exact.normalize():f} pieces in a {batch_size} g "
                f"batch; a piece ingredient needs a whole number. Use one of: {options}."
            }
        )

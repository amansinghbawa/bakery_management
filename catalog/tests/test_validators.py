"""T3-01 to T3-06: the shared recipe validator."""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from catalog.validators import validate_recipe_percentages, validate_weight_in_gm

D = Decimal


class RecipeValidatorTests(SimpleTestCase):
    def assert_invalid(self, lines, text):
        with self.assertRaises(ValidationError) as ctx:
            validate_recipe_percentages(lines)
        self.assertIn(text, str(ctx.exception))

    def test_total_of_100_is_valid(self):  # T3-01
        validate_recipe_percentages([(1, D("60.00")), (2, D("25.50")), (3, D("14.50"))])

    def test_totals_off_by_one_hundredth_are_rejected(self):  # T3-02
        self.assert_invalid([(1, D("60.00")), (2, D("39.99"))], "got 99.99")
        self.assert_invalid([(1, D("60.00")), (2, D("40.01"))], "got 100.01")

    def test_zero_or_negative_percentage_is_rejected(self):  # T3-03
        self.assert_invalid([(1, D("0")), (2, D("100"))], "above 0")
        self.assert_invalid([(1, D("-5")), (2, D("105"))], "above 0")

    def test_duplicate_ingredient_is_rejected(self):  # T3-04
        self.assert_invalid([(1, D("50")), (1, D("50"))], "more than once")

    def test_empty_recipe_is_rejected(self):  # T3-05
        self.assert_invalid([], "at least one ingredient")

    def test_three_decimal_places_are_rejected(self):  # T3-06
        self.assert_invalid([(1, D("33.333")), (2, D("66.667"))], "two decimal places")


class WeightValidatorTests(SimpleTestCase):
    def test_weight_of_one_unit(self):  # T3-27, as a unit test
        validate_weight_in_gm("g", D("1"))
        validate_weight_in_gm("piece", D("50"))
        for unit, weight in [("g", D("2")), ("ml", D("0")), ("piece", None)]:
            with self.subTest(unit=unit, weight=weight), self.assertRaises(ValidationError):
                validate_weight_in_gm(unit, weight)

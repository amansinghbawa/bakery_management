"""T3-07 to T3-10: pure costing functions."""

from decimal import Decimal

from django.test import SimpleTestCase

from catalog.costing import batch_cost, cost_price, margin_percent

D = Decimal


class CostingTests(SimpleTestCase):
    def test_single_ingredient_cost_price(self):  # T3-07
        self.assertEqual(cost_price([(D("2.00"), D("100"))], D("500"), 50), D("20.00"))

    def test_three_ingredients_match_hand_calculation(self):  # T3-08
        # Batch 1000 g: flour 0.04 x 600 = 24, sugar 0.06 x 250 = 15, butter 0.50 x 150 = 75.
        # 114.00 per batch / 20 units = 5.70.
        lines = [(D("0.0400"), D("60")), (D("0.0600"), D("25")), (D("0.5000"), D("15"))]
        self.assertEqual(batch_cost(lines, D("1000")), D("114.000000"))
        self.assertEqual(cost_price(lines, D("1000"), 20), D("5.70"))

    def test_rounding_happens_once_half_up(self):
        # 10.00 / 3 = 3.333... -> 3.33; 10.01 / 2 = 5.005 -> 5.01 (half up).
        self.assertEqual(cost_price([(D("1"), D("100"))], D("10"), 3), D("3.33"))
        self.assertEqual(cost_price([(D("1"), D("100"))], D("10.01"), 2), D("5.01"))

    def test_margin_percent(self):  # T3-09
        self.assertEqual(margin_percent(D("30.00"), D("20.00")), D("33.33"))

    def test_margin_with_zero_price(self):  # T3-10
        self.assertEqual(margin_percent(D("0"), D("20.00")), D("0"))

    def test_float_is_rejected(self):
        with self.assertRaises(TypeError):
            cost_price([(2.0, 100.0)], 500.0, 50)

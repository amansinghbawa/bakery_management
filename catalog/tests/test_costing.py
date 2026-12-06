"""T3-07 to T3-10: pure costing functions."""

from decimal import Decimal

from django.test import SimpleTestCase

from catalog.costing import (
    batch_cost,
    cost_price,
    line_amount,
    margin_percent,
    piece_percentages,
)

D = Decimal
ONE = D("1")


class CostingTests(SimpleTestCase):
    def test_single_ingredient_cost_price(self):  # T3-07
        # 100% of a 500 g batch at 2.00 per g = 1000.00 per batch, 50 units.
        amount = line_amount(D("100"), D("500"), ONE, "g")
        self.assertEqual(cost_price([(D("2.00"), amount)], 50), D("20.00"))

    def test_mixed_units_match_hand_calculation(self):  # T3-08
        # Batch 1000 g: flour 60% = 600 g; eggs 20% = 200 g = 4 pieces of 50 g;
        # milk 20% = 200 g = 194.17... ml at 1.03 g per ml.
        # 0.04 x 600 + 7.00 x 4 + 0.06 x 194.1747... = 24 + 28 + 11.6504... = 63.65 per batch.
        lines = [
            (D("0.0400"), line_amount(D("60"), D("1000"), ONE, "g")),
            (D("7.0000"), line_amount(D("20"), D("1000"), D("50"), "piece")),
            (D("0.0600"), line_amount(D("20"), D("1000"), D("1.03"), "ml")),
        ]
        self.assertEqual([lines[0][1], lines[1][1]], [D("600"), D("4")])
        self.assertEqual(cost_price(lines, 1), D("63.65"))
        self.assertEqual(cost_price(lines, 20), D("3.18"))

    def test_piece_amount_is_a_whole_count(self):
        # 13.79% of 1450 g is 199.955 g, 3.9991 eggs of 50 g: the rounded percentage of 4 eggs.
        self.assertEqual(line_amount(D("13.79"), D("1450"), D("50"), "piece"), D("4"))

    def test_piece_percentages(self):
        self.assertEqual(
            piece_percentages(D("1450"), D("50"))[:4],
            [(1, D("3.45")), (2, D("6.90")), (3, D("10.34")), (4, D("13.79"))],
        )
        self.assertEqual(len(piece_percentages(D("1000"), D("50"))), 20)  # 20 eggs is 100%
        self.assertEqual(piece_percentages(D("40"), D("50")), [])  # one egg outweighs the batch
        self.assertEqual(len(piece_percentages(D("9999999"), D("0.001"))), 100)  # bounded

    def test_rounding_happens_once_half_up(self):
        # 10.00 / 3 = 3.333... -> 3.33; 10.01 / 2 = 5.005 -> 5.01 (half up).
        self.assertEqual(cost_price([(ONE, D("10"))], 3), D("3.33"))
        self.assertEqual(cost_price([(ONE, D("10.01"))], 2), D("5.01"))
        self.assertEqual(batch_cost([(ONE, D("1.5")), (D("2"), D("2"))]), D("5.5"))

    def test_margin_percent(self):  # T3-09
        self.assertEqual(margin_percent(D("30.00"), D("20.00")), D("33.33"))

    def test_margin_with_zero_price(self):  # T3-10
        self.assertEqual(margin_percent(D("0"), D("20.00")), D("0"))

    def test_float_is_rejected(self):
        with self.assertRaises(TypeError):
            cost_price([(2.0, 500.0)], 50)

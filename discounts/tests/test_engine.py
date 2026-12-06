"""T5-01 to T5-11: the pure discount engine and business dates."""

from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

from django.test import SimpleTestCase
from hypothesis import given
from hypothesis import strategies as st

from discounts.dates import is_valid_on
from discounts.engine import LineInput, RuleInput, compute_discounts

D = Decimal


CAKES, BREAD = 1, 2  # category ids


def line(price="45.00", qty=6, item=1, category=CAKES, index=0):
    return LineInput(
        index=index, bakery_item_id=item, category_id=category, unit_price=D(price), quantity=qty
    )


def rule(
    id=1,
    kind="PERCENT",
    value="10",
    applies_to="ALL",
    category=None,
    item=None,
    min_qty=1,
    min_total="0",
    priority=0,
    valid_on=True,
):
    return RuleInput(
        id=id,
        priority=priority,
        discount_type=kind,
        value=D(value),
        applies_to=applies_to,
        category_id=category,
        bakery_item_id=item,
        min_quantity=min_qty,
        min_order_total=D(min_total),
        valid_on=valid_on,
    )


def amounts(lines, rules, subtotal=None):
    if subtotal is None:
        subtotal = sum((ln.unit_price * ln.quantity for ln in lines), D("0"))
    return [d.amount for d in compute_discounts(lines, rules, subtotal)]


class EngineTests(SimpleTestCase):
    def test_percent_discount(self):  # T5-01
        self.assertEqual(amounts([line("45.00", 6)], [rule(value="10")]), [D("27.00")])

    def test_fixed_discount_is_capped_at_unit_price(self):  # T5-02
        self.assertEqual(
            amounts([line("3.00", 4)], [rule(kind="FIXED", value="5.00")]), [D("12.00")]
        )

    def test_min_quantity(self):  # T5-03
        self.assertEqual(amounts([line(qty=4)], [rule(min_qty=5)]), [D("0.00")])
        self.assertEqual(amounts([line("10.00", 5)], [rule(min_qty=5)]), [D("5.00")])

    def test_min_order_total_uses_subtotal_before_discount(self):  # T5-04
        r = [rule(min_total="500")]
        self.assertEqual(amounts([line("499.00", 1)], r), [D("0.00")])
        self.assertEqual(amounts([line("500.00", 1)], r), [D("50.00")])

    def test_category_rule(self):  # T5-05
        lines = [
            line("10.00", 1, item=1, category=CAKES, index=0),
            line("10.00", 1, item=2, category=BREAD, index=1),
        ]
        self.assertEqual(
            amounts(lines, [rule(applies_to="CATEGORY", category=CAKES)]), [D("1.00"), D("0.00")]
        )

    def test_item_rule(self):  # T5-06
        lines = [line("10.00", 1, item=1, index=0), line("10.00", 1, item=2, index=1)]
        self.assertEqual(amounts(lines, [rule(applies_to="ITEM", item=2)]), [D("0.00"), D("1.00")])

    def test_priority_then_lower_id(self):  # T5-07
        low = rule(id=1, value="5", priority=1)
        high = rule(id=2, value="20", priority=5)
        result = compute_discounts([line("100.00", 1)], [low, high], D("100"))
        self.assertEqual((result[0].rule_id, result[0].amount), (2, D("20.00")))
        tie_a, tie_b = rule(id=7, value="30", priority=3), rule(id=4, value="10", priority=3)
        result = compute_discounts([line("100.00", 1)], [tie_a, tie_b], D("100"))
        self.assertEqual(result[0].rule_id, 4)

    def test_invalid_rule_is_ignored(self):  # T5-09 (engine side)
        self.assertEqual(amounts([line()], [rule(valid_on=False)]), [D("0.00")])

    def test_rounding_half_up(self):  # T5-11
        # 10% of 333.35 = 33.335 -> 33.34
        self.assertEqual(amounts([line("333.35", 1)], [rule(value="10")]), [D("33.34")])

    @given(
        price=st.decimals(min_value=0, max_value=10000, places=2, allow_nan=False),
        qty=st.integers(min_value=1, max_value=100),
        kind=st.sampled_from(["PERCENT", "FIXED"]),
        value=st.decimals(min_value=D("0.01"), max_value=1000, places=2, allow_nan=False),
    )
    def test_discount_never_negative_or_above_gross(self, price, qty, kind, value):  # T5-10
        if kind == "PERCENT":
            value = min(value, D("100"))
        amount = amounts([line(str(price), qty)], [rule(kind=kind, value=str(value))])[0]
        self.assertGreaterEqual(amount, 0)
        self.assertLessEqual(amount, price * qty)


class BusinessDateTests(SimpleTestCase):
    def test_valid_until(self):  # T5-08
        today = date(2026, 12, 5)

        def r(**kw):
            return SimpleNamespace(
                **{"is_active": True, "valid_from": None, "valid_until": None, **kw}
            )

        self.assertFalse(is_valid_on(r(valid_until=today - timedelta(days=1)), today))
        self.assertTrue(is_valid_on(r(valid_until=today), today))
        self.assertFalse(is_valid_on(r(valid_from=today + timedelta(days=1)), today))

    def test_inactive_rule(self):  # T5-09
        rule_obj = SimpleNamespace(is_active=False, valid_from=None, valid_until=None)
        self.assertFalse(is_valid_on(rule_obj, date(2026, 12, 5)))

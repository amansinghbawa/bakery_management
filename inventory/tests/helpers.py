from decimal import Decimal

from django.db.models import Sum

from catalog.models import BakeryItem
from inventory.models import InventoryMovement


def assert_ledger_matches_counter(testcase, obj):
    """Invariant (design.md 3): stock_quantity equals the sum of the target's ledger deltas."""
    obj.refresh_from_db()
    field = "bakery_item" if isinstance(obj, BakeryItem) else "ingredient"
    total = InventoryMovement.objects.filter(**{field: obj}).aggregate(s=Sum("delta"))["s"]
    testcase.assertEqual(Decimal(obj.stock_quantity), total or Decimal("0"))

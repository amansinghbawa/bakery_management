"""Order placement (design.md section 9). Prices and costs come from the server only."""

import hashlib
import json
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Prefetch
from django.utils import timezone
from rest_framework import status

from catalog.models import BakeryItem, RecipeLine
from common.exceptions import DomainError, InsufficientStock
from discounts.dates import business_today
from discounts.engine import LineInput, compute_discounts
from discounts.models import DiscountRule
from discounts.services import rule_inputs
from inventory.services import deduct_stock
from orders.models import Order, OrderLine
from orders.tasks import send_bill_email

ZERO = Decimal("0.00")


class IdempotencyConflict(DomainError):
    code = "idempotency_conflict"
    status_code = status.HTTP_409_CONFLICT


def merge_lines(items):
    """Sum quantities per bakery item. Returns {item_id: quantity} in item id order."""
    merged = {}
    for entry in items:
        merged[entry["bakery_item"]] = merged.get(entry["bakery_item"], 0) + entry["quantity"]
    over = [i for i, q in merged.items() if q > settings.ORDER_MAX_QTY_PER_LINE]
    if over:
        raise ValidationError(
            {"items": f"At most {settings.ORDER_MAX_QTY_PER_LINE} units per item (items {over})."}
        )
    return dict(sorted(merged.items()))


def request_hash(merged) -> str:
    return hashlib.sha256(json.dumps(merged, sort_keys=True).encode()).hexdigest()


def _window_start():
    return timezone.now() - timedelta(hours=settings.IDEMPOTENCY_WINDOW_HOURS)


def _replay(customer, key, digest):
    """The order for this key within the window, or None. Raises on a different payload."""
    order = Order.objects.filter(
        customer=customer, idempotency_key=key, created_at__gte=_window_start()
    ).first()
    if order is not None and order.request_hash != digest:
        raise IdempotencyConflict("This Idempotency-Key was used with a different request.")
    return order


def place_order(customer, items, idempotency_key=None):
    """Returns (order, created). created is False for an idempotent replay."""
    merged = merge_lines(items)
    digest = request_hash(merged)
    if idempotency_key:
        existing = _replay(customer, idempotency_key, digest)
        if existing:
            return existing, False
    try:
        with transaction.atomic():
            return _create(customer, merged, idempotency_key, digest), True
    except IntegrityError:
        # A parallel request with the same key committed first (design.md 9.1 step 10).
        existing = _replay(customer, idempotency_key, digest) if idempotency_key else None
        if existing is None:
            raise
        return existing, False


def _create(customer, merged, key, digest):
    if key:
        # A key past the window is free to reuse: clear it from the old order.
        Order.objects.filter(
            customer=customer, idempotency_key=key, created_at__lt=_window_start()
        ).update(idempotency_key=None, request_hash=None)

    # Lock items in id order so concurrent orders cannot deadlock.
    recipe = Prefetch("recipe_lines", queryset=RecipeLine.objects.select_related("ingredient"))
    items = {
        item.pk: item
        for item in BakeryItem.objects.select_for_update()
        .filter(pk__in=merged)
        .order_by("pk")
        .prefetch_related(recipe)
    }
    unknown = [i for i in merged if i not in items or not items[i].is_active]
    if unknown:
        raise ValidationError({"items": f"Unknown or unavailable bakery items: {unknown}."})
    short = [
        {"bakery_item": i, "requested": q, "available": items[i].stock_quantity}
        for i, q in merged.items()
        if items[i].stock_quantity < q
    ]
    if short:
        raise InsufficientStock(
            f"Not enough stock for {len(short)} item(s).", details={"lines": short}
        )

    lines = [
        LineInput(
            index=n,
            bakery_item_id=i,
            category=items[i].category,
            unit_price=items[i].selling_price,
            quantity=q,
        )
        for n, (i, q) in enumerate(merged.items())
    ]
    subtotal = sum((line.unit_price * line.quantity for line in lines), ZERO)
    discounts = compute_discounts(lines, rule_inputs(business_today()), subtotal)
    rule_names = dict(
        DiscountRule.objects.filter(pk__in=[d.rule_id for d in discounts if d.rule_id]).values_list(
            "pk", "name"
        )
    )

    order = Order.objects.create(
        customer=customer,
        idempotency_key=key or None,
        request_hash=digest if key else None,
        subtotal=ZERO,
        discount_total=ZERO,
        grand_total=ZERO,
        total_cost=ZERO,
    )
    rows = []
    for line, discount in zip(lines, discounts, strict=True):
        item = items[line.bakery_item_id]
        unit_cost = item.cost_price  # current ingredient costs, read inside this transaction
        gross = line.unit_price * line.quantity
        rows.append(
            OrderLine(
                order=order,
                bakery_item=item,
                item_name=item.name,
                quantity=line.quantity,
                unit_price=line.unit_price,
                line_discount=discount.amount,
                rule_name=rule_names.get(discount.rule_id, ""),
                line_total=gross - discount.amount,
                unit_cost=unit_cost,
                line_cost=unit_cost * line.quantity,
            )
        )
    OrderLine.objects.bulk_create(rows)

    order.subtotal = sum((r.gross for r in rows), ZERO)
    order.discount_total = sum((r.line_discount for r in rows), ZERO)
    order.grand_total = order.subtotal - order.discount_total
    order.total_cost = sum((r.line_cost for r in rows), ZERO)
    order.save(update_fields=["subtotal", "discount_total", "grand_total", "total_cost"])

    for row in rows:
        deduct_stock(target=row.bakery_item, quantity=row.quantity)

    # Email the bill PDF in the background, only once the order has committed (task 10).
    # robust: if the broker is down, the error is logged and the order still succeeds; the
    # customer can ask for the bill again with POST /orders/{id}/bill/email/.
    order_id = order.pk
    transaction.on_commit(lambda: send_bill_email.delay(order_id), robust=True)
    return order

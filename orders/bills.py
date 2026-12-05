"""Bills from stored snapshots only (design.md section 11). Nothing is recalculated."""

from discounts.dates import business_tz


def build_bill(order):
    return {
        "order_id": order.pk,
        "customer": order.customer.username,
        "status": order.status,
        "created_at": order.created_at.isoformat().replace("+00:00", "Z"),
        "created_at_local": order.created_at.astimezone(business_tz()).isoformat(),
        "lines": [
            {
                "index": n,
                "bakery_item": line.bakery_item_id,
                "item": line.item_name,
                "quantity": line.quantity,
                "unit_price": str(line.unit_price),
                "gross": str(line.gross),
                "discount": str(line.line_discount),
                "rule": line.rule_name or None,
                "line_total": str(line.line_total),
            }
            for n, line in enumerate(order.lines.all())
        ],
        "subtotal": str(order.subtotal),
        "discount_total": str(order.discount_total),
        "grand_total": str(order.grand_total),
    }

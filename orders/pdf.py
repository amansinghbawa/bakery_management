"""Bill PDF (task 10). Built from build_bill(), so it matches the API bill and has no cost data."""

from datetime import datetime
from io import BytesIO

from django.conf import settings
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

SHOP_NAME = "Bakery"
HEADER = ["#", "Item", "Qty", "Unit price", "Gross", "Discount", "Total"]


def render_bill_pdf(bill: dict) -> bytes:
    """bill: the dictionary from orders.bills.build_bill. Returns the PDF as bytes."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        title=f"Bill for order {bill['order_id']}",
        author=SHOP_NAME,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        # Text stays searchable in tests and by mail scanners; a bill is small either way.
        pageCompression=0,
        invariant=1,  # same input, same bytes
    )
    styles = getSampleStyleSheet()
    placed = datetime.fromisoformat(bill["created_at_local"])
    placed_text = f"{placed:%d %b %Y, %H:%M} ({settings.BUSINESS_TIMEZONE})"

    story = [
        Paragraph(f"{SHOP_NAME}: bill for order #{bill['order_id']}", styles["Title"]),
        Paragraph(f"Customer: {bill['customer']}", styles["Normal"]),
        Paragraph(f"Placed: {placed_text}", styles["Normal"]),
        Paragraph(f"Status: {bill['status']}", styles["Normal"]),
        Spacer(1, 6 * mm),
        _lines_table(bill),
        Spacer(1, 4 * mm),
    ]
    for line in bill["lines"]:
        if line["rule"]:
            story.append(Paragraph(f"{line['item']}: {line['rule']}", styles["Italic"]))
    doc.build(story)
    return buffer.getvalue()


def _lines_table(bill):
    rows = [HEADER]
    for n, line in enumerate(bill["lines"], start=1):
        rows.append(
            [
                str(n),
                line["item"],
                str(line["quantity"]),
                line["unit_price"],
                line["gross"],
                line["discount"],
                line["line_total"],
            ]
        )
    totals_start = len(rows)
    rows += [
        ["", "", "", "", "", "Subtotal", bill["subtotal"]],
        ["", "", "", "", "", "Discount", bill["discount_total"]],
        ["", "", "", "", "", "Grand total", bill["grand_total"]],
    ]
    table = Table(rows, colWidths=[8 * mm, 60 * mm, 12 * mm, 24 * mm, 22 * mm, 24 * mm, 24 * mm])
    table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEEEEE")),
                ("LINEBELOW", (0, 0), (-1, 0), 0.5, colors.grey),
                ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
                ("LINEABOVE", (0, totals_start), (-1, totals_start), 0.5, colors.grey),
                ("FONTNAME", (5, -1), (-1, -1), "Helvetica-Bold"),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return table

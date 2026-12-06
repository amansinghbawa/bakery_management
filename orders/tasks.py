"""Background tasks for orders (task 10)."""

import logging
from datetime import datetime
from smtplib import SMTPException

from celery import shared_task
from django.core.mail import EmailMessage
from django.utils import timezone

from orders.bills import build_bill
from orders.models import Order
from orders.pdf import render_bill_pdf

logger = logging.getLogger(__name__)


@shared_task(
    autoretry_for=(SMTPException, OSError),
    retry_backoff=True,  # 1s, 2s, 4s, ... between attempts
    retry_backoff_max=300,
    retry_jitter=True,
    max_retries=5,
)
def send_bill_email(order_id, requested_at=None):
    """Email the bill PDF to the order's customer.

    requested_at (ISO time) is set for a resend: the task sends unless the bill was already emailed
    after that time. Without it, the task sends only if the bill was never emailed.
    """
    order = (
        Order.objects.select_related("customer")
        .prefetch_related("lines")
        .filter(pk=order_id)
        .first()
    )
    if order is None:
        logger.warning("Bill email skipped: order %s does not exist.", order_id)
        return
    if _already_sent(order.bill_emailed_at, requested_at):
        return  # a retry, a redelivered task, or a resend already covered by a later send

    bill = build_bill(order)
    message = EmailMessage(
        subject=f"Your bill for order #{order.pk}",
        body=(
            f"Hello {order.customer.username},\n\n"
            f"Thank you for your order. Your bill for order #{order.pk} is attached.\n"
            f"Grand total: {bill['grand_total']}\n"
        ),
        to=[order.customer.email],
    )
    message.attach(f"bill-{order.pk}.pdf", render_bill_pdf(bill), "application/pdf")
    message.send()  # raises on failure, so autoretry_for retries it

    Order.objects.filter(pk=order.pk).update(bill_emailed_at=timezone.now())
    logger.info("Bill email sent for order %s.", order.pk)


def _already_sent(emailed_at, requested_at):
    if emailed_at is None:
        return False
    if requested_at is None:
        return True
    return emailed_at >= datetime.fromisoformat(requested_at)

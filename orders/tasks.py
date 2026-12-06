"""Background tasks for orders (task 10)."""

import logging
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
def send_bill_email(order_id):
    """Email the bill PDF to the order's customer. Does nothing if it was already sent."""
    order = (
        Order.objects.select_related("customer")
        .prefetch_related("lines")
        .filter(pk=order_id)
        .first()
    )
    if order is None:
        logger.warning("Bill email skipped: order %s does not exist.", order_id)
        return
    if order.bill_emailed_at is not None:
        return  # a retry or a redelivered task; the bill was already sent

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

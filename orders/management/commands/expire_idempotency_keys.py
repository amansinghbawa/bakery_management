from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from orders.models import Order

BATCH = 1000


class Command(BaseCommand):
    help = "Clear idempotency keys older than the window. Orders are kept."

    def handle(self, *args, **options):
        cutoff = timezone.now() - timedelta(hours=settings.IDEMPOTENCY_WINDOW_HOURS)
        total = 0
        while True:
            ids = list(
                Order.objects.filter(
                    idempotency_key__isnull=False, created_at__lt=cutoff
                ).values_list("pk", flat=True)[:BATCH]
            )
            if not ids:
                break
            total += Order.objects.filter(pk__in=ids).update(
                idempotency_key=None, request_hash=None
            )
        self.stdout.write(f"Cleared {total} idempotency keys")

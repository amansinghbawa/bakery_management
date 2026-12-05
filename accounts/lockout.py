"""Database-backed account lockout (design.md 5.4). Works during a Redis outage."""

from datetime import timedelta

from django.conf import settings
from django.db.models import F
from django.utils import timezone

from accounts.email import send_lock_notice
from accounts.models import User

WINDOW = timedelta(minutes=15)


def record_failure(user_id: int) -> None:
    now = timezone.now()
    # A failure older than the window starts a fresh count.
    User.objects.filter(pk=user_id, failed_login_at__lt=now - WINDOW).update(failed_login_count=0)
    User.objects.filter(pk=user_id).update(
        failed_login_count=F("failed_login_count") + 1, failed_login_at=now
    )
    locked = User.objects.filter(
        pk=user_id, failed_login_count__gte=settings.LOGIN_LOCK_THRESHOLD
    ).update(
        locked_until=now + timedelta(minutes=settings.LOGIN_LOCK_MINUTES),
        failed_login_count=0,
    )
    if locked:
        send_lock_notice(User.objects.get(pk=user_id))


def is_locked(user) -> bool:
    return user.locked_until is not None and user.locked_until > timezone.now()


def record_success(user_id: int) -> None:
    User.objects.filter(pk=user_id).update(
        failed_login_count=0, failed_login_at=None, locked_until=None
    )

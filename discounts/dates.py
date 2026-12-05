"""Discount dates are calendar dates in BUSINESS_TIMEZONE; timestamps are stored in UTC (8.1)."""

from zoneinfo import ZoneInfo

from django.conf import settings
from django.utils import timezone


def business_tz():
    return ZoneInfo(settings.BUSINESS_TIMEZONE)


def business_today():
    return timezone.now().astimezone(business_tz()).date()


def is_valid_on(rule, today) -> bool:
    if not rule.is_active:
        return False
    if rule.valid_from and today < rule.valid_from:
        return False
    if rule.valid_until and today > rule.valid_until:
        return False
    return True

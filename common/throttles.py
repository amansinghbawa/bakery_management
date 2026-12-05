"""DRF throttles with Redis counters, internal allowlist, and local fallback (design.md 5.2)."""

import logging

from django.core.cache import caches
from redis.exceptions import RedisError
from rest_framework.throttling import SimpleRateThrottle, UserRateThrottle

from common.allowlist import client_ip, is_internal

log = logging.getLogger("throttle")

# Auth scopes always apply, even to allowlisted addresses.
AUTH_SCOPES = frozenset({"login", "register", "email_resend"})


class SafeThrottleMixin:
    def allow_request(self, request, view):
        if self.scope not in AUTH_SCOPES and is_internal(request):
            return True
        try:
            return super().allow_request(request, view)
        except (RedisError, OSError) as exc:  # Redis unreachable
            log.error(
                "throttle backend unavailable; using local limiter",
                extra={"scope": self.scope, "error": str(exc)},
            )
            self.cache = caches["local"]  # per-process fallback
            return super().allow_request(request, view)


class SafeIPThrottle(SafeThrottleMixin, SimpleRateThrottle):
    scope = "ip"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": str(client_ip(request))}


class SafeUserThrottle(SafeThrottleMixin, UserRateThrottle):
    scope = "user"


class LoginThrottle(SafeIPThrottle):
    scope = "login"


class RegisterThrottle(SafeIPThrottle):
    scope = "register"


class EmailResendThrottle(SafeUserThrottle):
    scope = "email_resend"


class OrderThrottle(SafeUserThrottle):
    scope = "orders"

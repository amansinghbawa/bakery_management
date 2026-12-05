"""DRF throttles with Redis counters and a local fallback (design.md 5.1)."""

import logging

from django.core.cache import caches
from redis.exceptions import RedisError
from rest_framework.throttling import SimpleRateThrottle, UserRateThrottle

log = logging.getLogger("throttle")


class SafeThrottleMixin:
    def allow_request(self, request, view):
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
        # The socket address. X-Forwarded-For is client-controlled, so it is not trusted.
        return self.cache_format % {"scope": self.scope, "ident": request.META["REMOTE_ADDR"]}


class SafeUserThrottle(SafeThrottleMixin, UserRateThrottle):
    scope = "user"


class LoginThrottle(SafeIPThrottle):
    scope = "login"


class RegisterThrottle(SafeIPThrottle):
    scope = "register"


class OrderThrottle(SafeUserThrottle):
    scope = "orders"

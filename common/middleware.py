"""Per-IP limit that runs before authentication, so invalid-token floods are counted too."""

import logging
import time

from django.conf import settings
from django.core.cache import caches
from django.http import JsonResponse
from redis.exceptions import RedisError

from common.allowlist import client_ip, is_internal
from common.exceptions import error_body

log = logging.getLogger("throttle")
WINDOW_SECONDS = 60


def _count_hit(key):
    """Increment a fixed-window counter. Uses the local cache if Redis is unreachable."""
    try:
        cache = caches["default"]
        cache.add(key, 0, WINDOW_SECONDS)
        return cache.incr(key)
    except (RedisError, OSError) as exc:
        log.error(
            "throttle backend unavailable; using local limiter",
            extra={"scope": "ip", "error": str(exc)},
        )
        cache = caches["local"]
        cache.add(key, 0, WINDOW_SECONDS)
        return cache.incr(key)


class IPRateLimitMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not is_internal(request):
            bucket = int(time.time() // WINDOW_SECONDS)
            key = f"ratelimit:ip:{client_ip(request)}:{bucket}"
            if _count_hit(key) > settings.RATE_LIMIT_IP_PER_MINUTE:
                response = JsonResponse(error_body("throttled", "Too many requests."), status=429)
                response["Retry-After"] = str(WINDOW_SECONDS)
                return response
        return self.get_response(request)

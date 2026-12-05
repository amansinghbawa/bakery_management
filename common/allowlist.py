"""Client IP resolution and the internal-network allowlist (design.md 5.2)."""

import ipaddress

from django.conf import settings


def _networks(cidrs):
    return [ipaddress.ip_network(c, strict=False) for c in cidrs]


def _in_any(addr, networks) -> bool:
    return any(addr in net for net in networks)


def client_ip(request):
    """Return the real client address. Forwarded headers count only from trusted proxies."""
    peer = ipaddress.ip_address(request.META["REMOTE_ADDR"])
    trusted = _networks(settings.TRUSTED_PROXY_CIDRS)
    if not _in_any(peer, trusted):
        return peer  # headers from untrusted peers are ignored
    # Walk X-Forwarded-For from the right and stop at the first untrusted hop.
    hops = [h.strip() for h in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",") if h.strip()]
    for hop in reversed(hops):
        try:
            addr = ipaddress.ip_address(hop)
        except ValueError:
            break  # malformed value: stop trusting the chain
        if not _in_any(addr, trusted):
            return addr
    return peer


def is_internal(request) -> bool:
    return _in_any(client_ip(request), _networks(settings.INTERNAL_NETWORK_CIDRS))

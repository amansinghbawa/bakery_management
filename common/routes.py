"""Route declaration check (task 07.1): every API action must declare required_codes."""

from django.urls import URLPattern, URLResolver, get_resolver
from rest_framework.views import APIView

from accounts.permissions import HasCodes

# Views without permission codes, on purpose. Each needs a reason.
PUBLIC_VIEWS = {
    "RegisterView": "anonymous sign-up",
    "VerifyEmailView": "link from the verification email",
    "LoginView": "anonymous login",
    "TokenRefreshView": "refresh token is the credential",
    "TokenBlacklistView": "refresh token is the credential",
    "ResendVerificationView": "any signed-in user, so unverified users can verify",
}
PUBLIC_FUNCTIONS = {"healthz"}
HTTP_METHODS = ("get", "post", "put", "patch", "delete")


def iter_patterns(patterns=None, prefix=""):
    """Yield (route, callback) for every URL pattern, skipping the Django Admin site."""
    for entry in patterns if patterns is not None else get_resolver().url_patterns:
        if isinstance(entry, URLResolver):
            if entry.app_name == "admin":
                continue
            yield from iter_patterns(entry.url_patterns, prefix + str(entry.pattern))
        elif isinstance(entry, URLPattern):
            yield prefix + str(entry.pattern), entry.callback


def exposed_actions(callback):
    """Action names HasCodes will look up, for a DRF view callback."""
    cls = callback.cls
    allowed = set(cls.http_method_names)
    if getattr(callback, "actions", None):  # ViewSet
        return {action for method, action in callback.actions.items() if method in allowed}
    return {m for m in HTTP_METHODS if m in allowed and hasattr(cls, m)}


def undeclared_routes(patterns=None):
    """Routes with an action that has no required_codes entry. Empty when everything is declared."""
    offenders = []
    for route, callback in iter_patterns(patterns):
        cls = getattr(callback, "cls", None)
        if cls is None or not issubclass(cls, APIView):
            if callback.__name__ not in PUBLIC_FUNCTIONS:
                offenders.append(f"{route}: not a DRF view and not listed as public")
            continue
        if cls.__name__ in PUBLIC_VIEWS:
            continue
        if HasCodes not in cls.permission_classes:
            offenders.append(f"{route}: {cls.__name__} does not use HasCodes")
            continue
        declared = set(getattr(cls, "required_codes", {}))
        for action in sorted(exposed_actions(callback) - declared):
            offenders.append(f"{route}: {cls.__name__}.{action} has no required_codes")
    return offenders

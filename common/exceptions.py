"""One error shape for every response: {"error": {"code", "message", "details"}}."""

import logging

from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import JsonResponse
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.fields import get_error_detail
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger(__name__)

CODE_BY_STATUS = {
    status.HTTP_400_BAD_REQUEST: "validation_error",
    status.HTTP_401_UNAUTHORIZED: "unauthenticated",
    status.HTTP_403_FORBIDDEN: "permission_denied",
    status.HTTP_404_NOT_FOUND: "not_found",
    status.HTTP_405_METHOD_NOT_ALLOWED: "method_not_allowed",
    status.HTTP_429_TOO_MANY_REQUESTS: "throttled",
}


def error_body(code, message, details=None):
    return {"error": {"code": code, "message": message, "details": details}}


class DomainError(Exception):
    """A business rule failure with its own code and status, such as insufficient_stock."""

    code = "error"
    status_code = status.HTTP_400_BAD_REQUEST

    def __init__(self, message, details=None):
        super().__init__(message)
        self.message = message
        self.details = details


class InsufficientStock(DomainError):
    code = "insufficient_stock"
    status_code = status.HTTP_409_CONFLICT


def api_exception_handler(exc, context):
    if isinstance(exc, DomainError):
        return Response(error_body(exc.code, exc.message, exc.details), status=exc.status_code)
    if isinstance(exc, DjangoValidationError):
        # Services raise Django's ValidationError; answer 400 in the usual shape.
        exc = ValidationError(get_error_detail(exc))
    response = drf_exception_handler(exc, context)
    if response is None:
        # Not a DRF exception: log the traceback, return no internal detail.
        logger.exception("Unhandled error", exc_info=exc)
        return Response(
            error_body("server_error", "An unexpected error occurred."),
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    detail = response.data.get("detail") if isinstance(response.data, dict) else None
    code = CODE_BY_STATUS.get(response.status_code, "error")
    # Permission classes can set a specific code, such as email_not_verified.
    custom = getattr(detail, "code", None)
    is_custom = custom not in (None, "permission_denied")
    if response.status_code == status.HTTP_403_FORBIDDEN and is_custom:
        code = custom

    if response.status_code == status.HTTP_400_BAD_REQUEST:
        message, details = "Request validation failed.", response.data
    else:
        message, details = str(detail or "Request failed."), None

    response.data = error_body(code, message, details)
    return response


def not_found_view(request, exception=None):
    return JsonResponse(error_body("not_found", "Resource not found."), status=404)


def server_error_view(request):
    return JsonResponse(error_body("server_error", "An unexpected error occurred."), status=500)

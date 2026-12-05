"""URL configuration used only by tests: a view that raises, and a paginated list."""
from django.urls import path
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response  # noqa: F401

from common.pagination import StandardPagination


@api_view(["GET"])
@permission_classes([AllowAny])
def boom(request):
    raise RuntimeError("secret internal detail")


@api_view(["GET"])
@permission_classes([AllowAny])
def items(request):
    paginator = StandardPagination()
    page = paginator.paginate_queryset(list(range(150)), request, view=None)
    return paginator.get_paginated_response(page)


urlpatterns = [
    path("boom/", boom),
    path("items/", items),
]

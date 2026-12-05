"""Test-only URL conf: auth routes plus a stub endpoint that needs orders.place (T2-19)."""

from django.urls import include, path
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import Code, HasCodes
from common.health import healthz


class OrdersPlaceStub(APIView):
    permission_classes = [HasCodes]
    required_codes = {"post": [Code.ORDERS_PLACE]}

    def post(self, request):
        return Response({"ok": True})


urlpatterns = [
    path("healthz/", healthz),
    path("api/v1/auth/", include("accounts.urls")),
    path("api/v1/test/orders/", OrdersPlaceStub.as_view()),
]

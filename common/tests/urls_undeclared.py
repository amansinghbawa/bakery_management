"""A URL conf with one view that forgot required_codes, for T7-01."""

from django.urls import path
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import Code, HasCodes


class DeclaredView(APIView):
    permission_classes = [HasCodes]
    required_codes = {"get": [Code.PRODUCTS_VIEW_ACTIVE]}

    def get(self, request):
        return Response({})


class ForgotCodesView(APIView):
    permission_classes = [HasCodes]
    required_codes = {"get": [Code.PRODUCTS_VIEW_ACTIVE]}

    def get(self, request):
        return Response({})

    def post(self, request):  # no entry in required_codes
        return Response({})


urlpatterns = [path("ok/", DeclaredView.as_view()), path("forgot/", ForgotCodesView.as_view())]

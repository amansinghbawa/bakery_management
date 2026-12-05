from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import Code, HasCodes
from catalog.models import BakeryItem
from inventory.serializers import StockAdjustmentSerializer
from inventory.services import adjust_stock


class StockAdjustView(APIView):
    """POST /admin/bakery-items/{id}/stock/ with {"delta": <int>}."""

    permission_classes = [HasCodes]
    required_codes = {"post": [Code.INVENTORY_ADJUST]}

    def post(self, request, pk):
        target = get_object_or_404(BakeryItem, pk=pk)
        serializer = StockAdjustmentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        obj = adjust_stock(target=target, delta=serializer.validated_data["delta"])
        return Response(
            {"id": obj.pk, "name": obj.name, "stock_quantity": str(obj.stock_quantity)},
            status=status.HTTP_200_OK,
        )

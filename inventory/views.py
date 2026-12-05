from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import Code, HasCodes
from catalog.models import BakeryItem, Ingredient
from inventory.models import InventoryMovement
from inventory.serializers import MovementSerializer, StockAdjustmentSerializer
from inventory.services import adjust_stock


class StockAdjustView(APIView):
    """POST /admin/bakery-items/{id}/stock/ and /admin/ingredients/{id}/stock/."""

    model = None
    permission_classes = [HasCodes]
    required_codes = {"post": [Code.INVENTORY_ADJUST]}

    def post(self, request, pk):
        target = get_object_or_404(self.model, pk=pk)
        serializer = StockAdjustmentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        obj = adjust_stock(target=target, actor=request.user, **serializer.validated_data)
        return Response(
            {"id": obj.pk, "name": obj.name, "stock_quantity": str(obj.stock_quantity)},
            status=status.HTTP_200_OK,
        )


class InventorySummaryView(APIView):
    permission_classes = [HasCodes]
    required_codes = {"get": [Code.INVENTORY_VIEW]}

    def get(self, request):
        threshold = settings.INVENTORY_LOW_STOCK_THRESHOLD

        def rows(queryset, unit=None):
            return [
                {
                    "id": obj.pk,
                    "name": obj.name,
                    "unit": unit or obj.unit,
                    "stock_quantity": str(obj.stock_quantity),
                    "is_active": obj.is_active,
                    "low_stock": obj.stock_quantity <= threshold,
                }
                for obj in queryset
            ]

        return Response(
            {
                "low_stock_threshold": threshold,
                "bakery_items": rows(BakeryItem.objects.order_by("name"), unit="unit"),
                "ingredients": rows(Ingredient.objects.order_by("name")),
            }
        )


def _business_date(value, name):
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValidationError({name: "Use YYYY-MM-DD."}) from exc


class MovementListView(ListAPIView):
    """Paginated ledger. Filters: bakery_item, ingredient, date_from, date_to (business dates)."""

    serializer_class = MovementSerializer
    permission_classes = [HasCodes]
    required_codes = {"get": [Code.INVENTORY_VIEW_LEDGER]}

    def get_queryset(self):
        params = self.request.query_params
        queryset = InventoryMovement.objects.select_related("bakery_item", "ingredient", "actor")
        if params.get("bakery_item"):
            queryset = queryset.filter(bakery_item_id=params["bakery_item"])
        if params.get("ingredient"):
            queryset = queryset.filter(ingredient_id=params["ingredient"])
        tz = ZoneInfo(settings.BUSINESS_TIMEZONE)
        if params.get("date_from"):
            start = _business_date(params["date_from"], "date_from")
            queryset = queryset.filter(created_at__gte=datetime.combine(start, time.min, tz))
        if params.get("date_to"):
            end = _business_date(params["date_to"], "date_to") + timedelta(days=1)
            queryset = queryset.filter(created_at__lt=datetime.combine(end, time.min, tz))
        return queryset

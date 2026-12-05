from datetime import datetime, time, timedelta

from django.db.models import Count
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from accounts.permissions import Code, HasCodes
from common.throttles import OrderThrottle
from discounts.dates import business_tz
from orders.bills import build_bill
from orders.models import Order
from orders.serializers import AdminOrderSerializer, OrderSummarySerializer, PlaceOrderSerializer
from orders.services import place_order

MAX_KEY_LENGTH = 64


class OrderViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    """Customer orders. Each customer sees only their own; others' ids return 404."""

    permission_classes = [HasCodes]
    serializer_class = OrderSummarySerializer
    required_codes = {
        "create": [Code.ORDERS_PLACE],
        "list": [Code.ORDERS_VIEW_OWN],
        "retrieve": [Code.ORDERS_VIEW_OWN],
        "bill": [Code.ORDERS_VIEW_OWN],
    }

    def get_throttles(self):
        if self.action == "create":
            return [*super().get_throttles(), OrderThrottle()]
        return super().get_throttles()

    def get_queryset(self):
        queryset = Order.objects.filter(customer=self.request.user).select_related("customer")
        if self.action == "list":
            # Meta.ordering is ignored on GROUP BY queries, so order explicitly.
            return queryset.annotate(item_count=Count("lines")).order_by("-created_at", "-id")
        return queryset.prefetch_related("lines")

    def create(self, request, *args, **kwargs):
        key = request.headers.get("Idempotency-Key", "").strip() or None
        if key and len(key) > MAX_KEY_LENGTH:
            raise ValidationError({"Idempotency-Key": f"At most {MAX_KEY_LENGTH} characters."})
        serializer = PlaceOrderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order, created = place_order(request.user, serializer.validated_data["items"], key)
        order = self.get_queryset().get(pk=order.pk)
        code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
        return Response(build_bill(order), status=code)

    def retrieve(self, request, *args, **kwargs):
        return Response(build_bill(self.get_object()))

    @action(detail=True, methods=["get"])
    def bill(self, request, pk=None):
        return Response(build_bill(self.get_object()))


class AdminOrderViewSet(viewsets.ReadOnlyModelViewSet):
    """All orders with cost and margin. Filters: customer, date_from, date_to (business dates)."""

    serializer_class = AdminOrderSerializer
    permission_classes = [HasCodes]
    required_codes = {"list": [Code.ORDERS_VIEW_ALL], "retrieve": [Code.ORDERS_VIEW_ALL]}

    def get_queryset(self):
        params = self.request.query_params
        queryset = Order.objects.select_related("customer").prefetch_related("lines")
        if params.get("customer"):
            queryset = queryset.filter(customer_id=params["customer"])
        for name, op, shift in (("date_from", "gte", 0), ("date_to", "lt", 1)):
            if params.get(name):
                try:
                    day = datetime.strptime(params[name], "%Y-%m-%d").date()
                except ValueError as exc:
                    raise ValidationError({name: "Use YYYY-MM-DD."}) from exc
                bound = datetime.combine(day + timedelta(days=shift), time.min, business_tz())
                queryset = queryset.filter(**{f"created_at__{op}": bound})
        return queryset

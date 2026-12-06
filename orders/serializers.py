from django.conf import settings
from rest_framework import serializers

from orders.models import MAX_QTY_PER_LINE, Order, OrderLine


class OrderItemInputSerializer(serializers.Serializer):
    bakery_item = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField(min_value=1, max_value=MAX_QTY_PER_LINE)


class PlaceOrderSerializer(serializers.Serializer):
    """Only item ids and quantities are read. Prices sent by the client are ignored."""

    items = OrderItemInputSerializer(many=True, allow_empty=False)

    def validate_items(self, items):
        if len(items) > settings.ORDER_MAX_LINES:
            raise serializers.ValidationError(f"At most {settings.ORDER_MAX_LINES} lines.")
        return items


class OrderSummarySerializer(serializers.ModelSerializer):
    """Customer history row. No cost fields."""

    item_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Order
        fields = [
            "id",
            "status",
            "created_at",
            "subtotal",
            "discount_total",
            "grand_total",
            "item_count",
        ]


MARGIN = serializers.DecimalField(max_digits=7, decimal_places=2, read_only=True, allow_null=True)


class AdminOrderLineSerializer(serializers.ModelSerializer):
    margin_percent = MARGIN

    class Meta:
        model = OrderLine
        fields = [
            "id",
            "bakery_item",
            "item_name",
            "quantity",
            "unit_price",
            "line_discount",
            "rule_name",
            "line_total",
            "unit_cost",
            "line_cost",
            "margin_percent",
        ]


class AdminOrderSerializer(serializers.ModelSerializer):
    """Admin view with cost and margin. Never used for customers."""

    customer = serializers.CharField(source="customer.username")
    lines = AdminOrderLineSerializer(many=True)
    margin_percent = MARGIN

    class Meta:
        model = Order
        fields = [
            "id",
            "customer",
            "status",
            "created_at",
            "subtotal",
            "discount_total",
            "grand_total",
            "total_cost",
            "margin_percent",
            "lines",
        ]

from rest_framework import serializers

from catalog.serializers import CategoryField
from discounts.models import DiscountRule
from discounts.validators import validate_rule


class DiscountRuleSerializer(serializers.ModelSerializer):
    category = CategoryField(required=False, allow_null=True)

    class Meta:
        model = DiscountRule
        fields = [
            "id",
            "name",
            "discount_type",
            "value",
            "applies_to",
            "category",
            "bakery_item",
            "min_quantity",
            "min_order_total",
            "valid_from",
            "valid_until",
            "priority",
            "is_active",
        ]

    def validate(self, attrs):
        data = {**self._current(), **attrs}
        validate_rule({**data, "bakery_item": data.get("bakery_item")})
        return attrs

    def _current(self):
        if self.instance is None:
            return {}
        return {f: getattr(self.instance, f) for f in self.Meta.fields if f != "id"}

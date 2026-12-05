from rest_framework import serializers

from inventory.models import InventoryMovement
from inventory.services import ADMIN_REASONS


class StockAdjustmentSerializer(serializers.Serializer):
    delta = serializers.DecimalField(max_digits=14, decimal_places=3)
    reason = serializers.ChoiceField(choices=sorted(ADMIN_REASONS))
    note = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")


class MovementSerializer(serializers.ModelSerializer):
    target_name = serializers.SerializerMethodField()
    actor = serializers.CharField(source="actor.username", default=None, read_only=True)

    class Meta:
        model = InventoryMovement
        fields = [
            "id",
            "target_type",
            "bakery_item",
            "ingredient",
            "target_name",
            "delta",
            "reason",
            "actor",
            "note",
            "created_at",
        ]

    def get_target_name(self, movement) -> str:
        return str(movement.bakery_item or movement.ingredient)

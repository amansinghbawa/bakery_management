from rest_framework import serializers


class StockAdjustmentSerializer(serializers.Serializer):
    delta = serializers.IntegerField()

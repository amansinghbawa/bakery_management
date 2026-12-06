from rest_framework import viewsets

from accounts.permissions import Code, HasCodes
from discounts.models import DiscountRule
from discounts.serializers import DiscountRuleSerializer

MANAGE = [Code.DISCOUNTS_MANAGE]


class DiscountRuleAdminViewSet(viewsets.ModelViewSet):
    queryset = DiscountRule.objects.select_related("bakery_item", "category")
    serializer_class = DiscountRuleSerializer
    permission_classes = [HasCodes]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    required_codes = {
        "list": MANAGE,
        "retrieve": MANAGE,
        "create": MANAGE,
        "partial_update": MANAGE,
        "destroy": MANAGE,
    }

from django.db import transaction
from django.db.models import ProtectedError
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from accounts.permissions import Code, HasCodes
from catalog.models import BakeryItem, Category, Ingredient
from catalog.serializers import (
    BakeryItemAdminSerializer,
    CategorySerializer,
    IngredientSerializer,
    ProductPublicSerializer,
    RecipeReplaceSerializer,
    items_with_recipe,
    replace_recipe,
)
from common.exceptions import error_body

MANAGE = [Code.CATALOG_MANAGE]


class DeactivateMixin:
    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        obj = self.get_object()
        obj.is_active = False
        obj.save(update_fields=["is_active", "updated_at"])
        return Response(self.get_serializer(obj).data)


class IngredientAdminViewSet(
    DeactivateMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    queryset = Ingredient.objects.all()
    serializer_class = IngredientSerializer
    permission_classes = [HasCodes]
    http_method_names = ["get", "post", "patch", "head", "options"]
    required_codes = {
        "list": MANAGE,
        "retrieve": MANAGE,
        "create": MANAGE,
        "partial_update": MANAGE,
        "deactivate": MANAGE,
    }


class CategoryAdminViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Categories for items and category discount rules. One in use cannot be deleted."""

    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    permission_classes = [HasCodes]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    required_codes = {
        "list": MANAGE,
        "retrieve": MANAGE,
        "create": MANAGE,
        "partial_update": MANAGE,
        "destroy": MANAGE,
    }

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response(
                error_body("category_in_use", "Items or discount rules use this category."),
                status=status.HTTP_409_CONFLICT,
            )


class BakeryItemAdminViewSet(DeactivateMixin, viewsets.ModelViewSet):
    serializer_class = BakeryItemAdminSerializer
    permission_classes = [HasCodes]
    http_method_names = ["get", "post", "patch", "put", "delete", "head", "options"]
    required_codes = {
        "list": MANAGE,
        "retrieve": MANAGE,
        "create": MANAGE,
        "update": MANAGE,  # full PUT answers 405; declared so the view can say so
        "partial_update": MANAGE,
        "destroy": MANAGE,
        "deactivate": MANAGE,
        "recipe": MANAGE,
    }

    def get_queryset(self):
        return items_with_recipe()

    def update(self, request, *args, **kwargs):
        if not kwargs.get("partial"):
            # Full PUT on the item is not offered; PUT is only for .../recipe/.
            return Response(
                error_body("method_not_allowed", 'Method "PUT" not allowed.'),
                status=status.HTTP_405_METHOD_NOT_ALLOWED,
            )
        return super().update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            # Items with order lines are kept for bills and reports (task 05). Deactivate instead.
            return Response(
                error_body("item_in_use", "This item has orders. Deactivate it instead."),
                status=status.HTTP_409_CONFLICT,
            )

    @action(detail=True, methods=["put"])
    def recipe(self, request, pk=None):
        item = self.get_object()
        serializer = RecipeReplaceSerializer(data=request.data, context={"item": item})
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            replace_recipe(item, serializer.validated_data["recipe"])
        return Response(self.get_serializer(self.get_queryset().get(pk=item.pk)).data)


class ProductViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ProductPublicSerializer
    permission_classes = [HasCodes]
    required_codes = {"list": [Code.PRODUCTS_VIEW_ACTIVE], "retrieve": [Code.PRODUCTS_VIEW_ACTIVE]}

    def get_queryset(self):
        queryset = BakeryItem.objects.filter(is_active=True).select_related("category")
        category = self.request.query_params.get("category")
        search = self.request.query_params.get("search")
        if category:
            queryset = queryset.filter(category__name__iexact=category)
        if search:
            queryset = queryset.filter(name__icontains=search)
        return queryset

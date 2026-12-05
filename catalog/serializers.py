from django.db import transaction
from rest_framework import serializers

from catalog.models import BakeryItem, Ingredient, RecipeLine
from catalog.validators import validate_recipe_percentages


class IngredientSerializer(serializers.ModelSerializer):
    class Meta:
        model = Ingredient
        fields = ["id", "name", "unit", "cost_per_unit", "stock_quantity", "is_active"]
        # Stock changes go through the stock endpoint so every change is in the ledger (task 04).
        read_only_fields = ["id", "stock_quantity"]


class RecipeLineSerializer(serializers.ModelSerializer):
    ingredient = serializers.PrimaryKeyRelatedField(queryset=Ingredient.objects.all())
    ingredient_name = serializers.CharField(source="ingredient.name", read_only=True)

    class Meta:
        model = RecipeLine
        fields = ["ingredient", "ingredient_name", "percentage"]


def validate_recipe(lines):
    validate_recipe_percentages([(line["ingredient"].pk, line["percentage"]) for line in lines])
    return lines


def replace_recipe(item, lines):
    """Delete and recreate the recipe. Callers run this inside a transaction."""
    item.recipe_lines.all().delete()
    RecipeLine.objects.bulk_create(
        RecipeLine(bakery_item=item, ingredient=line["ingredient"], percentage=line["percentage"])
        for line in lines
    )


class BakeryItemAdminSerializer(serializers.ModelSerializer):
    """Admin view: includes recipe, cost price, and margin. Never used for customers."""

    recipe = RecipeLineSerializer(source="recipe_lines", many=True)
    cost_price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    margin_percent = serializers.DecimalField(max_digits=7, decimal_places=2, read_only=True)

    class Meta:
        model = BakeryItem
        fields = [
            "id",
            "name",
            "category",
            "description",
            "batch_size",
            "units_per_batch",
            "selling_price",
            "stock_quantity",
            "is_active",
            "recipe",
            "cost_price",
            "margin_percent",
        ]
        read_only_fields = ["id", "stock_quantity"]

    def validate_recipe(self, lines):
        return validate_recipe(lines)

    @transaction.atomic
    def create(self, validated_data):
        lines = validated_data.pop("recipe_lines")
        item = BakeryItem.objects.create(**validated_data)
        replace_recipe(item, lines)
        return item

    @transaction.atomic
    def update(self, instance, validated_data):
        lines = validated_data.pop("recipe_lines", None)
        instance = super().update(instance, validated_data)
        if lines is not None:
            replace_recipe(instance, lines)
        return instance


class RecipeReplaceSerializer(serializers.Serializer):
    recipe = RecipeLineSerializer(many=True)

    def validate_recipe(self, lines):
        return validate_recipe(lines)


class ProductPublicSerializer(serializers.ModelSerializer):
    """Customer view: no cost and no ingredient data (design.md section 6)."""

    in_stock = serializers.SerializerMethodField()

    class Meta:
        model = BakeryItem
        fields = [
            "id",
            "name",
            "category",
            "description",
            "selling_price",
            "stock_quantity",
            "in_stock",
        ]

    def get_in_stock(self, item) -> bool:
        return item.stock_quantity > 0

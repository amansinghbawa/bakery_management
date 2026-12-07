from django.db import transaction
from django.db.models import Prefetch
from rest_framework import serializers

from catalog.models import BakeryItem, Category, Ingredient, RecipeLine
from catalog.validators import (
    validate_active_ingredients,
    validate_recipe_percentages,
    validate_weight_in_gm,
    validate_whole_pieces,
)


def items_with_recipe():
    """One query for items and one for recipe lines with ingredients, whatever the recipe size."""
    lines = RecipeLine.objects.select_related("ingredient")
    return BakeryItem.objects.select_related("category").prefetch_related(
        Prefetch("recipe_lines", queryset=lines)
    )


class CategoryField(serializers.SlugRelatedField):
    """A category given and shown by name. The name must belong to an existing category; case
    is ignored, so "Cakes" finds "cakes". Unknown names are rejected rather than created."""

    default_error_messages = {
        "does_not_exist": 'Unknown category "{value}". Create it under /admin/categories/ first.',
    }

    def __init__(self, **kwargs):
        kwargs.setdefault("queryset", Category.objects.all())
        super().__init__(slug_field="name", **kwargs)

    def to_internal_value(self, data):
        try:
            return self.get_queryset().get(name__iexact=str(data).strip())
        except Category.DoesNotExist:
            self.fail("does_not_exist", slug_name=self.slug_field, value=data)
        except (TypeError, ValueError):
            self.fail("invalid")


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name"]
        read_only_fields = ["id"]

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Name cannot be blank.")
        taken = Category.objects.filter(name__iexact=value)
        if self.instance is not None:
            taken = taken.exclude(pk=self.instance.pk)
        if taken.exists():
            raise serializers.ValidationError("A category with this name already exists.")
        return value


class IngredientSerializer(serializers.ModelSerializer):
    class Meta:
        model = Ingredient
        fields = ["id", "name", "unit", "weight_in_gm", "cost_per_unit", "is_active"]
        read_only_fields = ["id"]

    def validate(self, attrs):
        current = self.instance
        unit = attrs.get("unit", current.unit if current else Ingredient.Unit.GRAM)
        if "weight_in_gm" not in attrs:
            if unit == Ingredient.Unit.GRAM:
                attrs["weight_in_gm"] = 1
            elif "unit" in attrs:
                raise serializers.ValidationError(
                    {"weight_in_gm": "Give the weight of one ml or one piece in grams."}
                )
        weight = attrs.get("weight_in_gm", current.weight_in_gm if current else None)
        validate_weight_in_gm(unit, weight)
        if current and current.recipe_lines.exists():
            # Recipes were costed and checked for whole pieces with this unit and weight.
            if unit != current.unit or weight != current.weight_in_gm:
                raise serializers.ValidationError(
                    {"unit": "The unit and weight cannot change while recipes use this ingredient."}
                )
        return attrs


class RecipeLineSerializer(serializers.ModelSerializer):
    """Input: ingredient and percentage of the batch. Weight and amount are shown as detail."""

    ingredient = serializers.PrimaryKeyRelatedField(queryset=Ingredient.objects.all())
    ingredient_name = serializers.CharField(source="ingredient.name", read_only=True)
    unit = serializers.CharField(source="ingredient.unit", read_only=True)
    weight_g = serializers.SerializerMethodField()
    amount = serializers.SerializerMethodField()

    class Meta:
        model = RecipeLine
        fields = ["ingredient", "ingredient_name", "percentage", "unit", "weight_g", "amount"]

    def get_weight_g(self, line) -> str:
        return f"{line.weight_for(line.bakery_item.batch_size):.3f}"

    def get_amount(self, line) -> str:
        """In the ingredient's unit: grams, millilitres, or a whole number of pieces."""
        return f"{line.amount_for(line.bakery_item.batch_size):.3f}"


def validate_recipe(lines):
    validate_recipe_percentages([(line["ingredient"].pk, line["percentage"]) for line in lines])
    validate_active_ingredients([line["ingredient"] for line in lines])
    return lines


def validate_pieces(batch_size, lines):
    """Piece ingredients must come to whole pieces in a batch of batch_size grams."""
    validate_whole_pieces(
        batch_size,
        [
            (line["ingredient"].name, line["ingredient"].weight_in_gm, line["percentage"])
            for line in lines
            if line["ingredient"].unit == Ingredient.Unit.PIECE
        ],
    )


def lock_item(pk):
    """The item, read with its row locked: the lock that stock changes and order placement take.

    Product changes made under it cannot interleave with an order reading the item's price and
    recipe, or overwrite a change committed since the request first read the item.
    """
    return BakeryItem.objects.select_for_update().get(pk=pk)


def replace_recipe(item, lines):
    """Delete and recreate the recipe under the item's row lock. Callers run it in a transaction."""
    lock_item(item.pk)
    item.recipe_lines.all().delete()
    RecipeLine.objects.bulk_create(
        RecipeLine(bakery_item=item, ingredient=line["ingredient"], percentage=line["percentage"])
        for line in lines
    )


class BakeryItemAdminSerializer(serializers.ModelSerializer):
    """Admin view: includes recipe, cost price, and margin. Never used for customers."""

    category = CategoryField()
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

    def validate(self, attrs):
        item = self.instance
        batch_size = attrs.get("batch_size", item.batch_size if item else None)
        lines = attrs.get("recipe_lines")
        if lines is None and item is not None and "batch_size" in attrs:
            # A new batch size changes how many pieces the current recipe's percentages give.
            current = item.recipe_lines.select_related("ingredient")
            lines = [
                {"ingredient": line.ingredient, "percentage": line.percentage} for line in current
            ]
        if lines:
            validate_pieces(batch_size, lines)
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        lines = validated_data.pop("recipe_lines")
        item = BakeryItem.objects.create(**validated_data)
        replace_recipe(item, lines)
        return items_with_recipe().get(pk=item.pk)  # fresh lines for the response

    @transaction.atomic
    def update(self, instance, validated_data):
        lines = validated_data.pop("recipe_lines", None)
        # Apply the change to a fresh, locked copy, not the one read before validation.
        instance = super().update(lock_item(instance.pk), validated_data)
        if lines is not None:
            replace_recipe(instance, lines)
        return items_with_recipe().get(pk=instance.pk)  # fresh lines for the response


class RecipeReplaceSerializer(serializers.Serializer):
    """PUT .../recipe/. Needs the item in the context, for its batch size."""

    recipe = RecipeLineSerializer(many=True)

    def validate_recipe(self, lines):
        validate_recipe(lines)
        validate_pieces(self.context["item"].batch_size, lines)
        return lines


class ProductPublicSerializer(serializers.ModelSerializer):
    """Customer view: no cost and no ingredient data (design.md section 6)."""

    category = serializers.CharField(source="category.name", read_only=True)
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

"""Ingredients, bakery items, and recipes (design.md 3 and 7). Cost is derived, not stored."""

from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models.functions import Lower

from catalog.costing import cost_price, line_amount, line_weight, margin_percent
from catalog.validators import validate_weight_in_gm
from common.models import TimeStampedModel

ZERO = Decimal("0")


class Ingredient(TimeStampedModel):
    class Unit(models.TextChoices):
        GRAM = "g", "Gram"
        MILLILITRE = "ml", "Millilitre"
        PIECE = "piece", "Piece"

    name = models.CharField(max_length=100, unique=True)
    unit = models.CharField(max_length=10, choices=Unit.choices, default=Unit.GRAM)
    # Weight of one unit in grams: 1 for g; what one millilitre or one piece weighs otherwise
    # (an egg is about 50 g). Recipe percentages are shares of a batch weight, so this converts
    # each line's grams into the ingredient's own unit for costing.
    weight_in_gm = models.DecimalField(
        max_digits=10,
        decimal_places=3,
        default=Decimal("1"),
        validators=[MinValueValidator(Decimal("0.001"))],
    )
    # Four places: a gram of flour can cost less than one paisa.
    cost_per_unit = models.DecimalField(
        max_digits=12, decimal_places=4, validators=[MinValueValidator(ZERO)]
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(cost_per_unit__gte=0), name="ingredient_cost_non_negative"
            ),
            models.CheckConstraint(
                condition=models.Q(weight_in_gm__gt=0), name="ingredient_weight_positive"
            ),
        ]

    def __str__(self):
        return self.name

    def clean(self):
        validate_weight_in_gm(self.unit, self.weight_in_gm)


class Category(TimeStampedModel):
    """Master data for items and category discount rules. A name is unique ignoring case, so
    "Cakes" and "cakes" cannot both exist, and a rule can only name a category that exists."""

    name = models.CharField(max_length=50)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"
        constraints = [
            models.UniqueConstraint(Lower("name"), name="category_name_unique_ci"),
        ]

    def __str__(self):
        return self.name


class BakeryItem(TimeStampedModel):
    name = models.CharField(max_length=100, unique=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="items")
    description = models.TextField(blank=True)
    # Weight of one batch in grams. Each recipe percentage is a share of it.
    batch_size = models.DecimalField(
        max_digits=10, decimal_places=3, validators=[MinValueValidator(Decimal("0.001"))]
    )
    units_per_batch = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    selling_price = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(ZERO)]
    )
    # Changed only through inventory.services (admin adjustments and order placement).
    stock_quantity = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(selling_price__gte=0), name="item_price_non_negative"
            ),
            models.CheckConstraint(
                condition=models.Q(stock_quantity__gte=0), name="item_stock_non_negative"
            ),
            models.CheckConstraint(
                condition=models.Q(units_per_batch__gt=0), name="item_units_per_batch_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(batch_size__gt=0), name="item_batch_size_positive"
            ),
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        # Stock is written only by inventory.services, which names it in update_fields. Any other
        # save of an existing item leaves it out, so an edit made from a copy read before a
        # concurrent order or restock cannot write the old stock back.
        if not self._state.adding and kwargs.get("update_fields") is None:
            kwargs["update_fields"] = [
                f.name
                for f in self._meta.concrete_fields
                if not f.primary_key and f.name != "stock_quantity"
            ]
        super().save(*args, **kwargs)

    def recipe_cost_lines(self):
        """(cost_per_unit, amount in the ingredient's unit). Uses prefetched lines when present."""
        return [
            (line.ingredient.cost_per_unit, line.amount_for(self.batch_size))
            for line in self.recipe_lines.all()
        ]

    @property
    def cost_price(self) -> Decimal:
        return cost_price(self.recipe_cost_lines(), self.units_per_batch)

    @property
    def margin_percent(self) -> Decimal:
        return margin_percent(self.selling_price, self.cost_price)


class RecipeLine(models.Model):
    bakery_item = models.ForeignKey(
        BakeryItem, on_delete=models.CASCADE, related_name="recipe_lines"
    )
    ingredient = models.ForeignKey(
        Ingredient, on_delete=models.PROTECT, related_name="recipe_lines"
    )
    percentage = models.DecimalField(
        max_digits=5, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["bakery_item", "ingredient"], name="recipe_line_unique_ingredient"
            ),
            models.CheckConstraint(
                condition=models.Q(percentage__gt=0, percentage__lte=100),
                name="recipe_line_percentage_range",
            ),
        ]

    def __str__(self):
        return f"{self.bakery_item} / {self.ingredient}: {self.percentage}%"

    def weight_for(self, batch_size) -> Decimal:
        """Grams of this ingredient in a batch of batch_size grams."""
        return line_weight(self.percentage, batch_size)

    def amount_for(self, batch_size) -> Decimal:
        """Amount in the ingredient's unit (g, ml, or whole pieces) in a batch of batch_size."""
        ingredient = self.ingredient
        return line_amount(self.percentage, batch_size, ingredient.weight_in_gm, ingredient.unit)

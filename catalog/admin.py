import json

from django import forms
from django.contrib import admin, messages
from django.contrib.admin.helpers import ActionForm
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count

from catalog.models import BakeryItem, Category, Ingredient, RecipeLine
from catalog.serializers import lock_item
from catalog.validators import (
    validate_active_ingredients,
    validate_recipe_percentages,
    validate_whole_pieces,
)
from common.exceptions import InsufficientStock
from inventory.services import adjust_stock


class StockActionForm(ActionForm):
    """Adds a quantity box next to the admin action dropdown."""

    quantity = forms.IntegerField(required=False, min_value=0)


class RestockMixin:
    """Admin 'Restock' action. Goes through adjust_stock, the same path as the API."""

    action_form = StockActionForm
    actions = ["restock"]

    @admin.action(description="Restock selected (enter quantity)")
    def restock(self, request, queryset):
        try:
            quantity = StockActionForm.base_fields["quantity"].clean(
                request.POST.get("quantity", "").strip()
            )
        except ValidationError:
            quantity = None
        if not quantity:
            self.message_user(request, "Enter a quantity above 0.", messages.ERROR)
            return
        try:
            with transaction.atomic():  # all selected records or none
                # Id order, as order placement locks items: the list may be sorted by any column,
                # and locking in that order could deadlock with an order for the same items.
                for obj in queryset.order_by("pk"):
                    adjust_stock(target=obj, delta=quantity)
        except (ValidationError, InsufficientStock) as exc:
            self.message_user(request, f"Restock failed: {exc}", messages.ERROR)
            return
        self.message_user(request, f"Restocked {queryset.count()} record(s) by {quantity}.")


class RecipeLineFormSet(forms.BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        kept = [
            form.cleaned_data
            for form in self.forms
            if form.cleaned_data
            and not form.cleaned_data.get("DELETE")
            and form.cleaned_data.get("ingredient")
            and form.cleaned_data.get("percentage") is not None
        ]
        try:
            # The same validators as the API.
            validate_recipe_percentages([(d["ingredient"].pk, d["percentage"]) for d in kept])
            validate_active_ingredients([d["ingredient"] for d in kept])
            batch_size = self.instance.batch_size  # the item form's value, already validated
            if batch_size:
                pieces = [
                    (d["ingredient"].name, d["ingredient"].weight_in_gm, d["percentage"])
                    for d in kept
                    if d["ingredient"].unit == Ingredient.Unit.PIECE
                ]
                validate_whole_pieces(batch_size, pieces)
        except ValidationError as exc:
            raise forms.ValidationError(exc.messages) from exc


class RecipeLineInline(admin.TabularInline):
    """Percentage of the batch is the input. For a piece ingredient the percentage box offers
    the values that give whole pieces (static/catalog/js/recipe_pieces.js)."""

    model = RecipeLine
    formset = RecipeLineFormSet
    extra = 1
    autocomplete_fields = ["ingredient"]
    fields = ("ingredient", "percentage", "amount")
    readonly_fields = ("amount",)

    class Media:
        js = ["catalog/js/recipe_pieces.js"]

    @admin.display(description="Amount in a batch")
    def amount(self, line):
        if not line.pk:
            return "-"
        unit = line.ingredient.unit
        # Three places, as in the API; trailing zeros dropped (900 g, 97.087 ml).
        amount = round(line.amount_for(line.bakery_item.batch_size), 3).normalize()
        return f"{amount:f} {unit}"

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name == "percentage":
            # Weights of the piece ingredients, so the script can list whole-piece percentages.
            pieces = Ingredient.objects.filter(unit=Ingredient.Unit.PIECE, is_active=True)
            weights = {str(pk): str(w) for pk, w in pieces.values_list("pk", "weight_in_gm")}
            field.widget.attrs["data-piece-weights"] = json.dumps(weights)
        return field


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "item_count")
    search_fields = ("name",)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(num_items=Count("items"))

    @admin.display(description="Items", ordering="num_items")
    def item_count(self, category):
        return category.num_items


@admin.register(Ingredient)
class IngredientAdmin(admin.ModelAdmin):
    list_display = ("name", "unit", "weight_in_gm", "cost_per_unit", "is_active")
    list_filter = ("is_active", "unit")
    search_fields = ("name",)

    def get_readonly_fields(self, request, obj=None):
        # As in the API: recipes were costed and checked for whole pieces with these values.
        if obj is not None and obj.recipe_lines.exists():
            return ("unit", "weight_in_gm")
        return ()

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name == "weight_in_gm":
            field.help_text = "Weight of one unit in grams: 1 for g; for example 50 for one egg."
        return field


@admin.register(BakeryItem)
class BakeryItemAdmin(RestockMixin, admin.ModelAdmin):
    list_display = (
        "name",
        "category",
        "selling_price",
        "cost_price",
        "margin_percent",
        "stock_quantity",
        "is_active",
    )
    list_filter = ("is_active", "category")
    search_fields = ("name", "category__name")
    autocomplete_fields = ["category"]
    readonly_fields = ("stock_quantity", "cost_price", "margin_percent")
    inlines = [RecipeLineInline]

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related("category")
            .prefetch_related("recipe_lines__ingredient")
        )

    def save_model(self, request, obj, form, change):
        if change:
            # The row lock every item change takes. The admin saves the form and the recipe inline
            # in one transaction, so the lock also covers the recipe replacement.
            lock_item(obj.pk)
        super().save_model(request, obj, form, change)

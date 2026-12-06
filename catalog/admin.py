from django import forms
from django.contrib import admin, messages
from django.contrib.admin.helpers import ActionForm
from django.core.exceptions import ValidationError
from django.db import transaction

from catalog.models import BakeryItem, Ingredient, RecipeLine
from catalog.serializers import lock_item
from catalog.validators import validate_active_ingredients, validate_recipe_percentages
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
        except ValidationError as exc:
            raise forms.ValidationError(exc.messages) from exc


class RecipeLineInline(admin.TabularInline):
    model = RecipeLine
    formset = RecipeLineFormSet
    extra = 1
    autocomplete_fields = ["ingredient"]


@admin.register(Ingredient)
class IngredientAdmin(admin.ModelAdmin):
    list_display = ("name", "unit", "cost_per_unit", "is_active")
    list_filter = ("is_active", "unit")
    search_fields = ("name",)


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
    search_fields = ("name", "category")
    readonly_fields = ("stock_quantity", "cost_price", "margin_percent")
    inlines = [RecipeLineInline]

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("recipe_lines__ingredient")

    def save_model(self, request, obj, form, change):
        if change:
            # The row lock every item change takes. The admin saves the form and the recipe inline
            # in one transaction, so the lock also covers the recipe replacement.
            lock_item(obj.pk)
        super().save_model(request, obj, form, change)

from django import forms
from django.contrib import admin, messages
from django.contrib.admin.helpers import ActionForm
from django.core.exceptions import ValidationError
from django.db import transaction

from catalog.models import BakeryItem, Ingredient, RecipeLine
from catalog.validators import validate_recipe_percentages
from common.exceptions import InsufficientStock
from inventory.services import adjust_stock


class StockActionForm(ActionForm):
    """Adds a quantity box next to the admin action dropdown."""

    quantity = forms.DecimalField(required=False, min_value=0, decimal_places=3, max_digits=14)


class RestockMixin:
    """Admin 'Restock' action. Goes through adjust_stock, so every change is in the ledger."""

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
                for obj in queryset:
                    adjust_stock(
                        target=obj,
                        delta=quantity,
                        reason="RESTOCK",
                        actor=request.user,
                        note="Django Admin",
                    )
        except (ValidationError, InsufficientStock) as exc:
            self.message_user(request, f"Restock failed: {exc}", messages.ERROR)
            return
        self.message_user(request, f"Restocked {queryset.count()} record(s) by {quantity}.")


class RecipeLineFormSet(forms.BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        lines = [
            (form.cleaned_data["ingredient"].pk, form.cleaned_data["percentage"])
            for form in self.forms
            if form.cleaned_data
            and not form.cleaned_data.get("DELETE")
            and form.cleaned_data.get("ingredient")
            and form.cleaned_data.get("percentage") is not None
        ]
        try:
            validate_recipe_percentages(lines)  # the same validator as the API
        except ValidationError as exc:
            raise forms.ValidationError(exc.messages) from exc


class RecipeLineInline(admin.TabularInline):
    model = RecipeLine
    formset = RecipeLineFormSet
    extra = 1
    autocomplete_fields = ["ingredient"]


@admin.register(Ingredient)
class IngredientAdmin(RestockMixin, admin.ModelAdmin):
    list_display = ("name", "unit", "cost_per_unit", "stock_quantity", "is_active")
    list_filter = ("is_active", "unit")
    search_fields = ("name",)
    readonly_fields = ("stock_quantity",)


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

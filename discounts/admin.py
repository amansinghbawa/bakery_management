from django.contrib import admin

from discounts.models import DiscountRule


@admin.register(DiscountRule)
class DiscountRuleAdmin(admin.ModelAdmin):
    # The model's clean() runs the shared rule validator, so the admin form rejects bad windows.
    list_display = (
        "name",
        "discount_type",
        "value",
        "applies_to",
        "priority",
        "valid_from",
        "valid_until",
        "is_active",
    )
    list_filter = ("is_active", "discount_type", "applies_to")
    search_fields = ("name",)
    autocomplete_fields = ["bakery_item", "category"]

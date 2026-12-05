from django.contrib import admin

from inventory.models import InventoryMovement


class ReadOnlyAdmin(admin.ModelAdmin):
    """Records that must not change: add, change, and delete are refused, not just hidden."""

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(InventoryMovement)
class InventoryMovementAdmin(ReadOnlyAdmin):
    list_display = (
        "created_at",
        "target_type",
        "bakery_item",
        "ingredient",
        "delta",
        "reason",
        "order",
        "actor",
    )
    list_filter = ("reason", "target_type")
    list_select_related = ("bakery_item", "ingredient", "order", "actor")
    date_hierarchy = "created_at"

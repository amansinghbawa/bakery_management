from django.contrib import admin

from orders.models import Order, OrderLine


class ReadOnlyAdmin(admin.ModelAdmin):
    """Records that must not change: add, change, and delete are refused, not just hidden."""

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class OrderLineInline(admin.TabularInline):
    model = OrderLine
    extra = 0
    can_delete = False
    fields = (
        "item_name",
        "quantity",
        "unit_price",
        "line_discount",
        "rule_name",
        "line_total",
        "unit_cost",
        "line_cost",
        "margin",
    )
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    @admin.display(description="Margin %")
    def margin(self, line):
        return line.margin_percent


@admin.register(Order)
class OrderAdmin(ReadOnlyAdmin):
    list_display = (
        "id",
        "customer",
        "status",
        "created_at",
        "grand_total",
        "total_cost",
        "bill_emailed_at",
    )
    list_filter = ("status",)
    search_fields = ("customer__username",)
    list_select_related = ("customer",)
    date_hierarchy = "created_at"
    inlines = [OrderLineInline]

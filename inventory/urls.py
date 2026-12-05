from django.urls import path

from catalog.models import BakeryItem, Ingredient
from inventory.views import InventorySummaryView, MovementListView, StockAdjustView

urlpatterns = [
    path(
        "admin/bakery-items/<int:pk>/stock/",
        StockAdjustView.as_view(model=BakeryItem),
        name="admin-bakery-item-stock",
    ),
    path(
        "admin/ingredients/<int:pk>/stock/",
        StockAdjustView.as_view(model=Ingredient),
        name="admin-ingredient-stock",
    ),
    path("admin/inventory/", InventorySummaryView.as_view(), name="admin-inventory"),
    path(
        "admin/inventory/movements/", MovementListView.as_view(), name="admin-inventory-movements"
    ),
]

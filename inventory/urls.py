from django.urls import path

from inventory.views import StockAdjustView

urlpatterns = [
    path(
        "admin/bakery-items/<int:pk>/stock/",
        StockAdjustView.as_view(),
        name="admin-bakery-item-stock",
    ),
]

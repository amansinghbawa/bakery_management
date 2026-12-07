from rest_framework.routers import DefaultRouter

from catalog.views import (
    BakeryItemAdminViewSet,
    CategoryAdminViewSet,
    IngredientAdminViewSet,
    ProductViewSet,
)

router = DefaultRouter()
router.include_root_view = False
router.register("admin/categories", CategoryAdminViewSet, basename="admin-category")
router.register("admin/ingredients", IngredientAdminViewSet, basename="admin-ingredient")
router.register("admin/bakery-items", BakeryItemAdminViewSet, basename="admin-bakery-item")
router.register("products", ProductViewSet, basename="product")

urlpatterns = router.urls

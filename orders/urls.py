from rest_framework.routers import DefaultRouter

from orders.views import AdminOrderViewSet, OrderViewSet

router = DefaultRouter()
router.include_root_view = False
router.register("orders", OrderViewSet, basename="order")
router.register("admin/orders", AdminOrderViewSet, basename="admin-order")

urlpatterns = router.urls

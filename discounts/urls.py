from rest_framework.routers import DefaultRouter

from discounts.views import DiscountRuleAdminViewSet

router = DefaultRouter()
router.include_root_view = False
router.register("admin/discount-rules", DiscountRuleAdminViewSet, basename="admin-discount-rule")

urlpatterns = router.urls

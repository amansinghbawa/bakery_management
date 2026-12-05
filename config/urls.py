from django.conf import settings
from django.contrib import admin
from django.urls import include, path

from common.health import healthz

urlpatterns = [
    path("healthz/", healthz, name="healthz"),
    path("api/v1/auth/", include("accounts.urls")),
    path("api/v1/", include("catalog.urls")),
    path("api/v1/", include("inventory.urls")),
    path("api/v1/", include("discounts.urls")),
    path("api/v1/", include("orders.urls")),
    path(settings.ADMIN_PATH, admin.site.urls),
]

handler404 = "common.exceptions.not_found_view"
handler500 = "common.exceptions.server_error_view"

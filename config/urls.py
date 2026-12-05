from django.conf import settings
from django.contrib import admin
from django.urls import path

from common.health import healthz

urlpatterns = [
    path("healthz/", healthz, name="healthz"),
    path(settings.ADMIN_PATH, admin.site.urls),
]

handler404 = "common.exceptions.not_found_view"
handler500 = "common.exceptions.server_error_view"

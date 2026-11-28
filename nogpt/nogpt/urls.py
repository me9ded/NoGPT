"""Root URL configuration for NoGPT."""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("allauth.urls")),
    path("submissions/", include("submissions.urls")),
    path("comparisons/", include("comparisons.urls")),
    path("", include("dashboard.urls")),
]

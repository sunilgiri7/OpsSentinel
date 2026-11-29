from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("api/v1/", include("foundation.urls")),
    path("admin/", admin.site.urls),
]

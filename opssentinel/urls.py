from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    # assurance routes are listed first: foundation's generic "<slug:kind>" registry route would
    # otherwise capture paths such as /contracts or /cases.
    path("api/v1/", include("assurance.urls")),
    path("api/v1/", include("foundation.urls")),
    path("admin/", admin.site.urls),
]

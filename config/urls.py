from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("conta/", include("allauth.urls")),
    path("", include("catalog.urls")),
]

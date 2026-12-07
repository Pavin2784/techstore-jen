from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "TechStore Administration"
admin.site.site_title = "TechStore Admin"
admin.site.index_title = "Manage products, orders and users"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("store.urls")),
]

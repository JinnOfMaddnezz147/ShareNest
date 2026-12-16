from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("django-admin/", admin.site.urls),  # Django's built-in admin (optional)
    path("", include("core.urls")),
    path("accounts/", include("accounts.urls")),
    path("communities/", include("communities.urls")),
    path("items/", include("items.urls")),
    path("bookings/", include("bookings.urls")),
    path("feedback/", include("feedback.urls")),
    path("", include("dashboard.urls")),
]

urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

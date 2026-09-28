"""Root URL configuration for Campus Compass.

Phase 1 only wires the Django admin and a placeholder landing page. Feature
routes (map, Near Me, clubs) are added by later phases.
"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.generic import TemplateView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", TemplateView.as_view(template_name="landing.html"), name="landing"),
    path("", include("resources.urls")),
]

# Serve uploaded media through Django during local development only. In
# production WhiteNoise handles static files and media needs real storage.
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

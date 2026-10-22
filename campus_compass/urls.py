"""Root URL configuration for Campus Compass.

Wires the Django admin, the placeholder landing page, and the Phase 3 campus
map (Group B). Further feature routes (Near Me, clubs) are added by later
phases.
"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth.views import LogoutView
from django.urls import include, path
from django.views.generic import TemplateView

from resources.account_views import signup
from resources.auth_rate_limit import limit_login
from resources.views import StudentLoginView, campus_map

urlpatterns = [
    path("admin/", admin.site.urls),
    path("map/", campus_map, name="map"),
    # The login view is unchanged; Phase 19h wraps it with a per-IP limit on failed attempts.
    path("accounts/login/", limit_login(StudentLoginView.as_view()), name="login"),
    path("signup/", signup, name="signup"),
    path("accounts/logout/", LogoutView.as_view(), name="logout"),
    path("", TemplateView.as_view(template_name="landing.html"), name="landing"),
    path("", include("resources.urls")),
]

# Serve uploaded media through Django during local development only. In
# production WhiteNoise handles static files and media needs real storage.
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

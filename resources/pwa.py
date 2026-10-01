"""Installable web app (Phase 3 task 9, Group B): the manifest and the
service worker.

Both are served by Django rather than as static files: the manifest needs
the hashed static URLs of its icons (``static()``), and the service worker
must be served from the site root (``/sw.js``) so its scope covers every
page. Neither touches the database or needs a login.

The worker deliberately caches nothing (see
``templates/resources/pwa/sw.js``): pages carry per-user, fast-changing
state (membership, sign-in, CSRF tokens), so a cached page would be wrong.
Offline use is Phase 9.
"""

from django.http import JsonResponse
from django.shortcuts import render
from django.templatetags.static import static
from django.views.decorators.http import require_safe

APP_NAME = "Campus Compass"
THEME_COLOR = "#005035"  # UNCC green, design reference --green
BACKGROUND_COLOR = "#f7f7f4"  # design reference --bg

# (file under static/icons/, size, purpose). make_pwa_icons draws these.
MANIFEST_ICONS = (
    ("icons/icon-192.png", "192x192", "any"),
    ("icons/icon-512.png", "512x512", "any"),
    ("icons/icon-maskable-512.png", "512x512", "maskable"),
)


@require_safe
def manifest(request):
    """The web app manifest, as ``application/manifest+json``."""
    data = {
        "id": "/map/",
        "name": APP_NAME,
        "short_name": APP_NAME,
        "description": "Find places on campus worth going to right now.",
        "start_url": "/map/",
        "scope": "/",
        "display": "standalone",
        "background_color": BACKGROUND_COLOR,
        "theme_color": THEME_COLOR,
        "icons": [
            {"src": static(path), "sizes": sizes, "type": "image/png", "purpose": purpose}
            for path, sizes, purpose in MANIFEST_ICONS
        ],
    }
    return JsonResponse(data, content_type="application/manifest+json")


@require_safe
def service_worker(request):
    """The service worker script at ``/sw.js``, never cached by the browser.

    ``Cache-Control: no-cache`` makes the browser check for a new worker on
    every load, so a fixed worker replaces a bad one straight away.
    """
    response = render(
        request,
        "resources/pwa/sw.js",
        content_type="text/javascript; charset=utf-8",
    )
    response["Cache-Control"] = "no-cache"
    return response

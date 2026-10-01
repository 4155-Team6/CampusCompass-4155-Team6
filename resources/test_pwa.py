"""Installable web app (Phase 3 task 9, Group B): manifest, service worker,
icons and the <head> tags every page carries.

In their own file (not appended to tests.py) so this work merges without an
end-of-file conflict. See docs/pipeline/group-b/07-pwa-and-phase6-plan.md,
Phase P.
"""

import io
import json
import re
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.staticfiles import finders
from django.core.management import call_command
from django.urls import reverse
from PIL import Image

GREEN = (0x00, 0x50, 0x35)

ICON_SIZES = {
    "icon-192.png": 192,
    "icon-512.png": 512,
    "icon-maskable-512.png": 512,
    "apple-touch-icon.png": 180,
    "favicon-32.png": 32,
}


def _manifest(client):
    return json.loads(client.get(reverse("pwa_manifest")).content)


def test_manifest_is_served_as_a_web_app_manifest(client):
    response = client.get("/manifest.webmanifest")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("application/manifest+json")
    data = json.loads(response.content)
    assert data["name"] == "Campus Compass"
    assert data["short_name"] == "Campus Compass"
    assert data["start_url"] == "/map/"
    assert data["scope"] == "/"
    assert data["display"] == "standalone"
    assert data["theme_color"] == "#005035"
    assert data["background_color"] == "#f7f7f4"


def test_manifest_lists_one_icon_of_each_kind(client):
    icons = _manifest(client)["icons"]
    kinds = sorted((icon["sizes"], icon["purpose"]) for icon in icons)
    assert kinds == [("192x192", "any"), ("512x512", "any"), ("512x512", "maskable")]
    assert all(icon["type"] == "image/png" for icon in icons)


def test_manifest_icons_and_head_assets_exist_as_static_files(client):
    for icon in _manifest(client)["icons"]:
        assert icon["src"].startswith("/static/icons/")
        assert finders.find(icon["src"].removeprefix("/static/")), icon["src"]
    for path in (
        "icons/favicon.svg",
        "icons/favicon-32.png",
        "icons/apple-touch-icon.png",
        "pwa/register-sw.js",
    ):
        assert finders.find(path), path


def test_service_worker_is_served_from_the_root_and_never_cached(client):
    assert reverse("service_worker") == "/sw.js"
    response = client.get("/sw.js")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/javascript")
    assert "no-cache" in response["Cache-Control"]
    body = response.content.decode()
    assert 'addEventListener("fetch"' in body
    assert '"navigate"' in body
    for forbidden in ("caches.open", "cache.put", "cache.add", "{%", "{{"):
        assert forbidden not in body


@pytest.mark.parametrize("url", ["/sw.js", "/manifest.webmanifest"])
def test_pwa_endpoints_refuse_posts(client, url):
    assert client.post(url).status_code == 405


@pytest.mark.django_db
@pytest.mark.parametrize("url", ["/", "/map/", "/accounts/login/"])
def test_every_page_links_the_manifest_icons_and_worker(client, url):
    content = client.get(url).content.decode()
    for fragment in (
        'rel="manifest" href="/manifest.webmanifest"',
        'rel="apple-touch-icon"',
        'name="apple-mobile-web-app-capable" content="yes"',
        'name="apple-mobile-web-app-status-bar-style" content="default"',
        'name="apple-mobile-web-app-title" content="Campus Compass"',
        'name="theme-color" content="#005035"',
        'data-sw-url="/sw.js"',
    ):
        assert fragment in content, (url, fragment)


@pytest.mark.parametrize("name, size", sorted(ICON_SIZES.items()))
def test_committed_icons_have_their_sizes_and_no_transparency(name, size):
    with Image.open(Path(settings.BASE_DIR) / "static" / "icons" / name) as image:
        assert image.size == (size, size)
        assert image.mode == "RGB"


def test_make_pwa_icons_draws_the_same_bytes_every_run(tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    call_command("make_pwa_icons", output=str(first), stdout=io.StringIO())
    call_command("make_pwa_icons", output=str(second), stdout=io.StringIO())
    for name, size in ICON_SIZES.items():
        with Image.open(first / name) as image:
            assert image.size == (size, size)
        assert (first / name).read_bytes() == (second / name).read_bytes(), name


def test_maskable_icon_is_green_outside_the_safe_zone():
    """Android may crop a maskable icon to a circle of 40% of its width."""
    with Image.open(
        Path(settings.BASE_DIR) / "static" / "icons" / "icon-maskable-512.png"
    ) as image:
        last = image.width - 1
        mid = image.width // 2
        for point in ((0, 0), (last, 0), (0, last), (last, last)):
            assert image.getpixel(point) == GREEN, point
        for point in ((mid, 0), (0, mid), (last, mid), (mid, last)):
            assert image.getpixel(point) == GREEN, point


def test_every_static_file_a_template_names_exists():
    """A {% static %} path missing from the manifest is a 500 on every page in
    production, and the tests' plain storage wouldn't notice, so check them."""
    pattern = re.compile(r"""{%\s*static\s+['"]([^'"]+)['"]\s*%}""")
    roots = [Path(settings.BASE_DIR) / "templates", Path(settings.BASE_DIR) / "resources"]
    missing = []
    for root in roots:
        for template in root.rglob("*.html"):
            for path in pattern.findall(template.read_text("utf-8")):
                if not finders.find(path):
                    missing.append((str(template), path))
    assert not missing

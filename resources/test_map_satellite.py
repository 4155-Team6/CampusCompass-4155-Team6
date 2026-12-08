"""The map's Map / Satellite toggle: what the server sends, and what the script promises."""

import json
import re
from pathlib import Path

import pytest
from django.conf import settings
from django.urls import reverse

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = (ROOT / "static" / "resources" / "map.js").read_text("utf-8")
WORKER = (ROOT / "resources" / "templates" / "resources" / "pwa" / "sw.js").read_text("utf-8")


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def _page(client):
    return client.get(reverse("map")).content.decode()


def _map_data(page):
    found = re.search(
        r'<script id="cc-map-data" type="application/json">(.*?)</script>', page, re.S
    )
    return json.loads(found.group(1))


@pytest.mark.django_db
def test_the_provider_comes_from_settings(client, settings):
    settings.MAP_SATELLITE_TILE_URL = "https://tiles.example.test/{z}/{y}/{x}"
    settings.MAP_SATELLITE_ATTRIBUTION = "Imagery: Example <b>"
    settings.MAP_SATELLITE_MAX_NATIVE_ZOOM = 17
    assert _map_data(_page(client))["satellite"] == {
        "url": "https://tiles.example.test/{z}/{y}/{x}",
        "attribution": "Imagery: Example <b>",
        "max_native_zoom": 17,
    }


def test_the_default_is_esri_with_its_credit_and_no_key():
    assert "World_Imagery" in settings.MAP_SATELLITE_TILE_URL
    assert "key=" not in settings.MAP_SATELLITE_TILE_URL
    assert "Esri" in settings.MAP_SATELLITE_ATTRIBUTION


@pytest.mark.django_db
def test_the_toggle_renders_with_map_pressed(client):
    page = _page(client)
    assert 'role="group" aria-label="Map view" hidden' in page
    assert 'data-layer="map" aria-pressed="true">Map</button>' in page
    assert 'data-layer="satellite" aria-pressed="false">Satellite</button>' in page


def test_the_choice_is_stored_safely_and_the_url_is_not_written_into_the_script():
    assert 'LAYER_KEY = "cc-map-layer"' in SCRIPT
    assert SCRIPT.count("Storage is blocked") == 2
    assert "arcgisonline" not in SCRIPT


def test_the_service_worker_still_caches_no_tiles():
    assert "caches.open" not in WORKER and "cache.put" not in WORKER

"""Phase 12 task 1: the Directions button on the building and resource pages, the map
panels and the Near Me rows. ``directions_url`` itself is tested with the Phase 12
backend; this file tests that the pages and the map use it."""

import re
from decimal import Decimal

import pytest
from django.template.loader import render_to_string
from django.test import override_settings
from django.urls import reverse

from resources.directions import directions_for, directions_url, prefers_apple_maps
from resources.models import Building, Resource
from resources.tests import _map_js_code

_PLAIN_STATIC_STORAGE = override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
)

IOS_UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15"
ANDROID_UA = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 Chrome/120 Mobile"


def make_building():
    return Building.objects.create(
        name="Atkins",
        campus_number="0004",
        latitude=Decimal("35.305808"),
        longitude=Decimal("-80.732184"),
        building_type="academic",
    )


# --- Phase 12 task 1: the pages ------------------------------------------------


def _directions_links(html):
    """Every anchor on the page that points at a maps app."""
    return re.findall(
        r"<a [^>]*href=\"https://(?:www\.google\.com/maps|maps\.apple\.com)[^>]*>", html
    )


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_the_building_page_has_both_directions_links_as_real_new_tab_links(client):
    building = make_building()
    html = client.get(reverse("building_detail", args=[building.pk])).content.decode()
    urls = directions_url(building.latitude, building.longitude)
    links = _directions_links(html)
    assert len(links) == 4  # Google and Apple in the header and again on the side map card
    assert any(f'href="{urls.google}"'.replace("&", "&amp;") in link for link in links)
    assert any(f'href="{urls.apple}"'.replace("&", "&amp;") in link for link in links)
    for link in links:
        assert 'target="_blank"' in link and 'rel="noopener"' in link


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_the_resource_page_has_both_directions_links(client):
    resource = Resource.objects.create(
        name="Study nook", latitude=Decimal("35.3061"), longitude=Decimal("-80.7322")
    )
    html = client.get(reverse("resource_detail", args=[resource.pk])).content.decode()
    links = _directions_links(html)
    # Google and Apple, in the header and again on the side column's map card.
    assert len(links) == 4
    assert len(set(re.findall(r'href="([^"]+)"', " ".join(links)))) == 2
    assert all('target="_blank"' in x and 'rel="noopener"' in x for x in links)


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_ios_gets_apple_maps_first_and_other_devices_get_google_first(client):
    building = make_building()
    url = reverse("building_detail", args=[building.pk])
    ios = client.get(url, HTTP_USER_AGENT=IOS_UA).content.decode()
    android = client.get(url, HTTP_USER_AGENT=ANDROID_UA).content.decode()
    assert ios.index("maps.apple.com") < ios.index("google.com/maps")
    assert android.index("google.com/maps") < android.index("maps.apple.com")


def test_the_directions_partial_renders_nothing_without_a_directions_key():
    html = render_to_string("resources/_directions.html", {"directions": None})
    assert html.strip() == ""
    html = render_to_string("resources/_directions.html", {})
    assert "Directions" not in html


def test_directions_for_is_none_when_the_place_has_no_usable_coordinates():
    class Place:
        latitude = None
        longitude = Decimal("-80.7")

    assert directions_for(Place()) is None
    Place.latitude = Decimal("95")  # out of range
    assert directions_for(Place()) is None
    Place.latitude = Decimal("35.3")
    assert set(directions_for(Place())) == {"google", "apple"}


def test_only_ios_browsers_prefer_apple_maps():
    assert prefers_apple_maps(IOS_UA)
    assert prefers_apple_maps("Mozilla/5.0 (iPad; CPU OS 17_0 like Mac OS X)")
    assert not prefers_apple_maps(ANDROID_UA)
    assert not prefers_apple_maps("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)")
    assert not prefers_apple_maps("")
    assert not prefers_apple_maps(None)


# --- Phase 12 task 1: the map panels and Near Me rows --------------------------


def test_map_js_builds_directions_links_that_open_in_a_new_tab_without_opener():
    code = _map_js_code()
    helper = code[code.index("function directionsLinks") : code.index("function tipSummary")]
    assert 'target: "_blank"' in helper
    assert 'rel: "noopener"' in helper
    assert "return null;" in helper  # no `directions` key: no button
    assert "https:" in helper  # only https links are ever rendered


def test_map_js_shows_directions_in_every_panel():
    code = _map_js_code()
    resource = code[
        code.index("function openResourcePanel") : code.index("function openBuildingPanel")
    ]
    building = code[
        code.index("function openBuildingPanel") : code.index("function openParkingPanel")
    ]
    parking = code[code.index("function openParkingPanel") : code.index("function closeOpenPanel")]
    assert "directionsLinks(r)" in resource
    assert "directionsLinks(b)" in building
    assert "directionsLinks(p)" in parking
    # Phase 19e: saved Near me rows keep only id, name, walk time and status (no links to store);
    # tapping a row opens that place's panel, which has the Directions.
    near_me = code[code.index("function nearMeItem") : code.index("function savedTimeText")]
    assert "openResourcePanel(r)" in near_me

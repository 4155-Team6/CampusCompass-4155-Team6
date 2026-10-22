"""Phase 20f D: "Explore" is now "Resources" in the nav, tab bar, page titles, breadcrumbs and the
Saved page's link. The route (/map/) and the url name ``map`` are unchanged."""

import re
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.urls import resolve, reverse

from resources.models import Building, Resource

pytestmark = pytest.mark.django_db
User = get_user_model()


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def pages(client):
    building = Building.objects.create(
        name="Renamehall", campus_number="5", latitude=Decimal("35.3"), longitude=Decimal("-80.7")
    )
    resource = Resource.objects.create(
        name="Renameroom", building=building, latitude=Decimal("35.3"), longitude=Decimal("-80.7")
    )
    client.force_login(User.objects.create_user("renamer", password="pw"))
    return {
        "landing": reverse("landing"),
        "map": reverse("map"),
        "saved": reverse("saved"),
        "profile": reverse("profile"),
        "building": reverse("building_detail", args=[building.pk]),
        "resource": reverse("resource_detail", args=[resource.pk]),
    }


def test_the_url_name_and_path_are_unchanged():
    assert reverse("map") == "/map/"
    assert resolve("/map/").url_name == "map"


def test_both_navs_say_resources_on_every_page(client, pages):
    for name, url in pages.items():
        html = client.get(url).content.decode()
        nav = html[html.index('<nav class="cc-nav"') : html.index('<nav class="cc-tabbar"')]
        tabbar = html[
            html.index('<nav class="cc-tabbar"') : html.index(
                "</nav>", html.index('<nav class="cc-tabbar"')
            )
        ]
        for bar in (nav, tabbar):
            assert f'href="{reverse("map")}"' in bar and "<span>Resources</span>" in bar, name
            assert not re.search(r">\s*(Explore|Map)\s*<", bar), name


def test_the_map_page_title_says_resources(client, pages):
    html = client.get(pages["map"]).content.decode()
    assert "<title>Campus Compass — Resources</title>" in html


def test_breadcrumbs_start_with_resources(client, pages):
    for key in ("building", "resource"):
        html = client.get(pages[key]).content.decode()
        crumbs = html[html.index('aria-label="Breadcrumb"') :]
        crumbs = crumbs[: crumbs.index("</nav>")]
        assert f'<a href="{reverse("map")}">Resources</a>' in crumbs and "Explore" not in crumbs


def test_the_saved_page_links_to_resources(client, pages):
    html = client.get(pages["saved"]).content.decode()
    assert f'href="{reverse("map")}">Open Resources</a>' in html


def test_no_page_shows_the_word_explore_as_a_label(client, pages):
    for name, url in pages.items():
        html = client.get(url).content.decode()
        assert not re.search(r">\s*(Open )?Explore\s*<", html), name
        assert "— Explore</title>" not in html, name

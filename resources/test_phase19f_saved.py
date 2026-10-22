"""Phase 19f A: the Saved page as a card grid (docs/redesign/Saved.dc.html)."""

import re
from datetime import time
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from resources import saved_cards
from resources.models import (
    Building,
    BuildingAccessWindow,
    Category,
    Favorite,
    ParkingFacility,
    Resource,
    Tip,
)

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def make_user(name="saver"):
    return get_user_model().objects.create_user(username=name, password="pw")


def make_building(name="Atkins", number="0004"):
    return Building.objects.create(
        name=name,
        campus_number=number,
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
        building_type="academic",
    )


def make_resource(name="Lobby seating", building=None, icon="armchair", floor=""):
    resource = Resource.objects.create(
        name=name,
        building=building,
        floor=floor,
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
    )
    category = Category.objects.create(name=f"Cat {name}", icon_key=icon)
    resource.categories.add(category)
    return resource


def save(user, obj):
    kind = "building" if isinstance(obj, Building) else "resource"
    Favorite.objects.create(user=user, target_type=kind, target_id=obj.pk)


def page(client, **params):
    return client.get(reverse("saved"), params).content.decode()


# --- structure --------------------------------------------------------------------------


def test_each_saved_place_is_a_card_with_name_icon_remove_and_a_real_link(client):
    user = make_user()
    client.force_login(user)
    building = make_building()
    resource = make_resource(building=building, floor="2")
    save(user, building)
    save(user, resource)
    content = page(client)
    assert content.count('class="cc-saved-card"') == 2
    assert (
        f'<a class="cc-card-link" href="{reverse("building_detail", args=[building.pk])}">Atkins</a>'
        in content
    )
    assert f'href="{reverse("resource_detail", args=[resource.pk])}">Lobby seating</a>' in content
    assert "Building 0004" in content and "Atkins · floor 2" in content
    assert "cc-pi-tile--accent" in content and "cc-pi-tile--rest" in content  # type icons


def test_remove_posts_to_the_existing_toggle_and_comes_back_with_the_filters(client):
    user = make_user()
    client.force_login(user)
    building = make_building()
    save(user, building)
    content = page(client, type="buildings", sort="name")
    form = content[content.index('class="cc-card-remove-form"') :][:900]
    assert f'action="{reverse("favorite_toggle")}"' in content
    assert 'name="target_type" value="building"' in form
    assert f'name="target_id" value="{building.pk}"' in form
    assert 'name="next" value="/saved/?type=buildings&amp;sort=name"' in form
    assert 'aria-label="Remove Atkins from Saved"' in form
    response = client.post(
        reverse("favorite_toggle"),
        {"target_type": "building", "target_id": building.pk, "next": "/saved/?type=buildings"},
    )
    assert response.status_code == 302 and response["Location"] == "/saved/?type=buildings"
    assert not Favorite.objects.filter(user=user).exists()


def test_signed_out_visitors_get_the_sign_in_prompt_not_a_redirect(client):
    response = client.get(reverse("saved"))
    assert response.status_code == 200
    assert 'href="/accounts/login/?next=/saved/"' in response.content.decode()


def test_an_account_with_nothing_saved_gets_an_empty_state_with_a_link_to_explore(client):
    client.force_login(make_user())
    content = page(client)
    assert "Star more places" in content
    assert f'href="{reverse("map")}">Open Resources</a>' in content
    assert "cc-saved-card" not in content
    assert "cc-filters-row" not in content


# --- filters and sort ----------------------------------------------------------------------


def test_type_filters_are_links_with_counts_and_narrow_the_grid(client):
    user = make_user()
    client.force_login(user)
    building = make_building()
    save(user, building)
    save(user, make_resource("Bench"))
    save(user, make_resource("Couch", icon="armchair"))
    content = page(client)
    assert re.search(
        r'<a class="cc-filter" href="\?sort=recent" aria-current="true">All <em>3</em></a>', content
    )
    assert "Buildings <em>1</em>" in content and "Places <em>2</em>" in content
    only_buildings = page(client, type="buildings")
    assert only_buildings.count('class="cc-saved-card"') == 1 and "Atkins" in only_buildings
    assert 'href="?type=buildings&amp;sort=recent" aria-current="true"' in only_buildings
    only_places = page(client, type="resources")
    assert only_places.count('class="cc-saved-card"') == 2 and "Bench" in only_places
    assert "Atkins" not in only_places.split("cc-saved-grid")[1]


def test_an_unknown_filter_or_sort_falls_back_instead_of_failing(client):
    user = make_user()
    client.force_login(user)
    save(user, make_building())
    for params in (
        {"type": "events"},
        {"sort": "nearest"},
        {"type": "<script>alert(1)</script>", "sort": "x"},
    ):
        content = page(client, **params)
        assert content.count('class="cc-saved-card"') == 1
        assert "<script>alert" not in content and "&lt;script&gt;" not in content


def test_sort_by_name_orders_a_to_z_and_recent_keeps_the_saved_order(client):
    user = make_user()
    client.force_login(user)
    for name in ("Zebra", "Apple", "Mango"):
        save(user, make_resource(name))
    by_name = [
        m for m in re.findall(r'cc-card-link" href="[^"]+">([^<]+)<', page(client, sort="name"))
    ]
    assert by_name == ["Apple", "Mango", "Zebra"]
    recent = re.findall(r'cc-card-link" href="[^"]+">([^<]+)<', page(client))
    assert recent == ["Mango", "Apple", "Zebra"]  # newest saved first


def test_a_filter_with_no_matches_says_so_and_offers_all(client):
    user = make_user()
    client.force_login(user)
    save(user, make_building())
    content = page(client, type="resources")
    assert "Nothing saved of this type" in content
    assert f'href="{reverse("saved")}">Show all</a>' in content


def test_parking_stays_off_the_page(client):
    user = make_user()
    client.force_login(user)
    lot = ParkingFacility.objects.create(
        name="Union Deck",
        facility_type="deck",
        permit_type="student",
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
    )
    Favorite.objects.create(user=user, target_type="parking", target_id=lot.pk)
    content = page(client)
    assert "Union Deck" not in content and "Star more places" in content


# --- status pill and newest tip ----------------------------------------------------------------


def test_a_building_card_shows_its_door_access_level_never_times(client):
    user = make_user()
    client.force_login(user)
    building = make_building()
    save(user, building)
    assert "Access unknown" in page(client)
    from datetime import datetime
    from zoneinfo import ZoneInfo

    for day_type in ("weekday", "weekend"):
        BuildingAccessWindow.objects.create(
            building=building,
            schedule_type="term",
            day_type=day_type,
            start_time=time(0, 0),
            end_time=time(23, 59),
            access_level="open",
        )
    content = page(client)
    assert 'cc-tag cc-tag--rest">Open to all<' in content
    assert not re.search(r"\d{1,2}:\d{2}|\b(AM|PM)\b", content.split("cc-saved-grid")[1])
    assert datetime.now(ZoneInfo("America/New_York"))  # (the card is computed for "now")


def test_a_resource_shows_its_availability_tip_or_else_its_buildings_access(client):
    user = make_user()
    client.force_login(user)
    building = make_building()
    resource = make_resource(building=building)
    save(user, resource)
    assert "Access unknown" in page(client)  # no availability tip: the building's access
    Tip.objects.create(
        user=user,
        resource=resource,
        tip_type="availability",
        availability_signal="moderate",
        text="Couches free",
    )
    content = page(client)
    assert 'cc-tag cc-tag--food">Moderate<' in content
    assert "Access unknown" not in content


def test_the_newest_active_tip_is_shown_and_expired_ones_are_not(client):
    from datetime import timedelta

    from django.utils import timezone

    user = make_user()
    client.force_login(user)
    building = make_building()
    save(user, building)
    Tip.objects.create(user=user, building=building, tip_type="heads_up", text="Older tip")
    Tip.objects.create(user=user, building=building, tip_type="issue", text="Newest <b>tip</b>")
    Tip.objects.create(
        user=user,
        building=building,
        tip_type="heads_up",
        text="Expired",
        expires_at=timezone.now() - timedelta(hours=1),
    )
    content = page(client)
    assert "Newest &lt;b&gt;tip&lt;/b&gt;" in content  # escaped, not HTML
    assert "Older tip" not in content and "Expired" not in content
    assert 'cc-tag cc-tag--warn">Issue<' in content


def test_a_long_tip_is_cut_to_a_snippet():
    assert len(saved_cards._snippet("word " * 100)) <= saved_cards.TIP_SNIPPET_CHARS
    assert saved_cards._snippet("word " * 100).endswith("…")
    assert saved_cards._snippet("short") == "short"


def test_queries_do_not_grow_with_the_number_of_saved_places(client):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    user = make_user()
    client.force_login(user)
    building = make_building()
    save(user, building)  # both kinds are saved from the start: one lookup per kind either way
    for index in range(2):
        resource = make_resource(f"First {index}", building=building)
        save(user, resource)
        Tip.objects.create(user=user, resource=resource, tip_type="heads_up", text="x")
    page(client)  # warm up
    with CaptureQueriesContext(connection) as few:
        page(client)
    for index in range(10):
        extra_building = make_building(f"Hall {index}", f"{index:04}")
        extra = make_resource(f"Extra {index}", building=extra_building)
        save(user, extra_building)
        save(user, extra)
        Tip.objects.create(user=user, building=extra_building, tip_type="heads_up", text="y")
    with CaptureQueriesContext(connection) as many:
        page(client)
    assert len(many) == len(few)


def test_the_stylesheet_uses_tokens_only_and_44px_targets():
    from pathlib import Path

    from django.conf import settings

    css = (Path(settings.BASE_DIR) / "static" / "css" / "account-pages.css").read_text("utf-8")
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", css)
    for selector in (".cc-filter {", ".cc-btn {", ".cc-card-remove {"):
        block = css[css.index(selector) :][:500]
        assert re.search(r"(min-height|height): 2\.75rem", block), selector

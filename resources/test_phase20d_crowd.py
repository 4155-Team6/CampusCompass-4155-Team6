"""Phase 20d: how crowded each place is, on Explore. The map payload carries ``crowd`` and
``crowd_age_min`` for every building and resource from its newest live availability tip; map.js
draws a dot with words and adds a "Not full" chip. Ranking, tips logic and models are untouched."""

import itertools
import re
from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from resources.models import Building, Resource, Tip
from resources.tests import _map_js_code, _map_payload_from
from resources.tip_display import crowd_by_place

pytestmark = pytest.mark.django_db
User = get_user_model()
_n = itertools.count(1)


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def author():
    return User.objects.create_user("signaller", password="pw")


def building(name=None):
    return Building.objects.create(
        name=name or f"B{next(_n)}",
        campus_number=str(next(_n)),
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
    )


def resource(bld=None, name=None):
    return Resource.objects.create(
        name=name or f"R{next(_n)}",
        building=bld,
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
    )


def signal(author, signal_value, *, building=None, resource=None, minutes_ago=0, **extra):
    tip = Tip.objects.create(
        user=author,
        building=building,
        resource=resource,
        tip_type="availability",
        availability_signal=signal_value,
        **extra,
    )
    if minutes_ago:
        Tip.objects.filter(pk=tip.pk).update(
            created_at=timezone.now() - timedelta(minutes=minutes_ago)
        )
    return tip


def entry(client, kind, obj):
    payload = _map_payload_from(client.get(reverse("map")))
    return next(row for row in payload[kind] if row["id"] == obj.id)


def test_a_resource_carries_its_newest_signal_and_its_age(client, author):
    r = resource(building())
    signal(author, "empty", resource=r, minutes_ago=50)
    signal(author, "full", resource=r, minutes_ago=15)
    row = entry(client, "resources", r)
    assert row["crowd"] == "full" and 14 <= row["crowd_age_min"] <= 16


@pytest.mark.parametrize("value", ["empty", "moderate", "full"])
def test_each_signal_value_comes_through(client, author, value):
    r = resource()
    signal(author, value, resource=r)
    assert entry(client, "resources", r)["crowd"] == value


def test_a_place_with_no_signal_has_null_crowd_and_age(client):
    r, b = resource(), building()
    assert (
        entry(client, "resources", r)["crowd"],
        entry(client, "resources", r)["crowd_age_min"],
    ) == (None, None)
    row = entry(client, "buildings", b)
    assert row["crowd"] is None and row["crowd_age_min"] is None


def test_a_building_uses_only_its_own_tip(client, author):
    b = building()
    inside = resource(b)
    signal(author, "full", building=b)  # about the building itself
    signal(author, "empty", resource=inside)  # about a room: the building must not change
    assert entry(client, "buildings", b)["crowd"] == "full"
    assert entry(client, "resources", inside)["crowd"] == "empty"


def test_a_room_tip_that_also_names_the_building_does_not_mark_the_building(client, author):
    b = building()
    room = resource(b)
    signal(author, "full", building=b, resource=room)
    assert entry(client, "buildings", b)["crowd"] is None
    assert entry(client, "resources", room)["crowd"] == "full"


def test_a_building_is_never_an_average_of_what_is_inside(client, author):
    b = building()
    for value in ("full", "full", "empty"):
        signal(author, value, resource=resource(b))
    assert entry(client, "buildings", b)["crowd"] is None


def test_an_expired_availability_tip_is_ignored(client, author):
    r = resource()
    signal(author, "full", resource=r, expires_at=timezone.now() - timedelta(minutes=1))
    assert entry(client, "resources", r)["crowd"] is None


def test_a_resolved_availability_tip_is_ignored(client, author):
    r = resource()
    tip = signal(author, "full", resource=r)
    Tip.objects.filter(pk=tip.pk).update(status=Tip.Status.RESOLVED)
    assert entry(client, "resources", r)["crowd"] is None


def test_an_older_live_tip_shows_when_the_newest_is_expired(client, author):
    r = resource()
    signal(author, "moderate", resource=r, minutes_ago=30)
    signal(
        author, "full", resource=r, minutes_ago=5, expires_at=timezone.now() - timedelta(minutes=1)
    )
    assert entry(client, "resources", r)["crowd"] == "moderate"


def test_other_tip_types_are_not_a_crowd_signal(client, author):
    r = resource()
    Tip.objects.create(user=author, resource=r, tip_type="issue", text="Broken chair")
    assert entry(client, "resources", r)["crowd"] is None


def test_crowd_by_place_is_one_query_however_many_places(author, django_assert_num_queries):
    for _ in range(12):
        signal(author, "moderate", resource=resource(building()))
        signal(author, "full", building=building())
    with django_assert_num_queries(1):
        by_building, by_resource = crowd_by_place()
    assert len(by_building) == 12 and len(by_resource) == 12


def test_the_map_page_stays_a_fixed_number_of_queries(
    client, author, django_assert_max_num_queries
):
    for _ in range(25):
        signal(author, "full", resource=resource(building()))
    with django_assert_max_num_queries(15):
        assert client.get(reverse("map")).status_code == 200


# --- map.js ---------------------------------------------------------------------------------------


def test_map_js_has_the_not_full_chip_and_hides_only_full_places():
    code = _map_js_code()
    assert '"Not full"' in code and "toggleNotFull" in code
    not_full = code[code.index("function notFullOk") :][:400]
    assert 'if (place.crowd === "full") return false;' in not_full
    assert "place.availability && place.availability.full" in not_full  # a lot with no space left
    # It joins the existing rules in refreshPins instead of replacing them.
    pins = code[code.index("function refreshPins") : code.index('map.on("zoomend"')]
    assert "notFullOk(b)" in pins and "notFullOk(r)" in pins
    assert "matchesFilter(r)" in pins and "eventsOnlyFilter" in pins and "hasFilter()" in pins


def test_the_not_full_choice_is_remembered_and_shared():
    code = _map_js_code()
    assert 'NOT_FULL_KEY = "cc-notfull"' in code and 'params.set("hide_full", "1")' in code
    assert 'params.delete("notfull")' in code and 'urlParams.has("hide_full")' in code
    assert "window.localStorage.getItem(NOT_FULL_KEY)" in code


def test_the_dot_comes_with_words_in_the_hover_card_and_the_panel_header():
    code = _map_js_code()
    assert "place.crowd_label + " in code and '", reported " + crowdAgeText(place)' in code
    assert 'moderate: "Busy"' not in code  # the words come from the payload (resources/crowd.py)
    assert '"aria-hidden": "true"' in code[code.index("function crowdNode") :][:600]
    assert "nodes.push(crowdNode(place));" in code
    assert "crowdNode(r)" in code and "crowdNode(b)" in code
    assert "if (!place.crowd" in code  # no dot without a live signal


def test_the_dot_colours_are_theme_tokens():
    from pathlib import Path

    from django.conf import settings

    css = (Path(settings.BASE_DIR) / "static" / "css" / "site.css").read_text("utf-8")
    block = css[css.index("/* Crowding (Phase 20d)") :][:1600]
    assert not re.search(r"#[0-9a-fA-F]{3,6}\b", block)
    for token in ("var(--rest)", "var(--food)", "var(--warn)"):
        assert token in block


def test_ranking_still_reads_latest_signals_unchanged():
    from resources import tips

    assert callable(tips.latest_signals)

"""Phase 19f A (Group B): Saved cards, filters, sort, mini map, redesign.css.

docs/pipeline/group-b/17-phase19-remaining-plan.md Phase 1. The page is
resources.student_views.saved_view + saved.html; card shaping is
resources.saved_display.saved_cards. Users here are password-free
(force_login), per the team rule of never writing the seed password.
"""

import datetime
import re
from decimal import Decimal
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from resources.access import access_now
from resources.access_display import access_display
from resources.models import Building, Category, Favorite, ParkingFacility, Resource, Tip
from resources.saved_display import saved_cards

User = get_user_model()


def _user(username="saver"):
    return User.objects.create_user(username=username)


def _building(name="Woodward Hall", campus_number="25", **extra):
    return Building.objects.create(
        name=name,
        campus_number=campus_number,
        latitude=Decimal("35.307"),
        longitude=Decimal("-80.735"),
        building_type="academic",
        **extra,
    )


def _resource(name="2nd floor lounge", building=None, **extra):
    return Resource.objects.create(
        name=name,
        building=building,
        latitude=Decimal("35.3071"),
        longitude=Decimal("-80.7351"),
        **extra,
    )


def _parking(name="Union Deck", total=16, occupied=6):
    return ParkingFacility.objects.create(
        name=name,
        facility_type=ParkingFacility.FacilityType.DECK,
        latitude=Decimal("35.308"),
        longitude=Decimal("-80.733"),
        total_spaces=total,
        occupied_spaces=occupied,
    )


def _save(user, target, minutes_ago=0):
    """A favourite with an explicit saved time, so ordering never depends on
    two rows getting different clock readings."""
    kind = {Building: "building", Resource: "resource", ParkingFacility: "parking"}[type(target)]
    favorite = Favorite.objects.create(user=user, target_type=kind, target_id=target.pk)
    Favorite.objects.filter(pk=favorite.pk).update(
        created_at=timezone.now() - datetime.timedelta(minutes=minutes_ago)
    )
    return favorite


def _three(user):
    building = _building()
    resource = _resource(building=building, floor="2")
    parking = _parking()
    _save(user, building, minutes_ago=30)
    _save(user, resource, minutes_ago=20)
    _save(user, parking, minutes_ago=10)
    return building, resource, parking


def _main(content):
    return content[content.index("<main>") : content.index("</main>")]


@pytest.mark.django_db
def test_anonymous_saved_still_prompts_sign_in(client):
    response = client.get(reverse("saved"))
    assert response.status_code == 200
    assert 'href="/accounts/login/?next=/saved/"' in response.content.decode()


@pytest.mark.django_db
def test_no_favourites_shows_the_empty_state_and_no_map(client):
    client.force_login(_user())
    content = client.get(reverse("saved")).content.decode()
    assert "Nothing saved yet" in content
    assert 'href="/map/">Open Explore</a>' in content
    assert "cc-saved-map" not in content
    assert "leaflet" not in content


@pytest.mark.django_db
def test_three_kinds_show_names_counts_building_number_and_simulated_parking(client):
    user = _user()
    building, resource, parking = _three(user)
    client.force_login(user)

    content = client.get(reverse("saved")).content.decode()

    for name in (building.name, resource.name, parking.name):
        assert name in content
    for chip in ("All 3", "Buildings 1", "Resources 1", "Parking 1"):
        assert chip in content
    assert "Building 25" in content
    assert "Woodward Hall, floor 2" in content
    assert "10 of 16 spaces free" in content
    assert "Simulated" in content
    assert "3 places you starred, with what is open right now" in content
    # The map data and the Leaflet assets only load when there are pins.
    assert 'id="cc-saved-map-data"' in content
    assert "unpkg.com/leaflet@1.9.4/dist/leaflet.js" in content


@pytest.mark.django_db
def test_building_card_uses_access_display_at_the_frozen_instant():
    user = _user()
    building, _resource_, _parking_ = _three(user)
    at = timezone.make_aware(datetime.datetime(2026, 10, 14, 10, 0))
    expected = access_display(
        access_now(building, at), at=at, schedule_status=building.access_schedule_status
    )

    cards = saved_cards(user, at=at)["cards"]

    card = next(c for c in cards if c["kind"] == "building")
    assert card["subtitle"] == "Building 25"
    assert card["status"][0]["text"] == expected["label"]
    # The resource inside it shows the same building access pill.
    resource_card = next(c for c in cards if c["kind"] == "resource")
    assert resource_card["status"][0]["text"] == expected["label"]


@pytest.mark.django_db
def test_type_filter_marks_its_chip_and_unknown_type_means_all(client):
    user = _user()
    building, resource, parking = _three(user)
    client.force_login(user)

    only_parking = _main(client.get(reverse("saved"), {"type": "parking"}).content.decode())
    assert parking.name in only_parking
    assert building.name not in only_parking
    assert resource.name not in only_parking
    assert 'href="?type=parking&amp;sort=saved" aria-current="true">Parking 1' in only_parking

    bogus = _main(client.get(reverse("saved"), {"type": "bogus"}).content.decode())
    for name in (building.name, resource.name, parking.name):
        assert name in bogus
    assert 'href="?type=all&amp;sort=saved" aria-current="true">All 3' in bogus


@pytest.mark.django_db
def test_a_filter_with_nothing_in_it_says_so(client):
    user = _user()
    _save(user, _building())
    client.force_login(user)
    content = client.get(reverse("saved"), {"type": "parking"}).content.decode()
    assert "No saved parking yet." in content
    assert "Star more places" in content


@pytest.mark.django_db
def test_sort_by_name_is_case_insensitive_and_default_is_newest_saved(client):
    user = _user()
    _save(user, _building("beta Hall", "2"), minutes_ago=1)
    _save(user, _building("Alpha Hall", "1"), minutes_ago=5)
    _save(user, _building("Gamma Hall", "3"), minutes_ago=10)
    client.force_login(user)

    default = client.get(reverse("saved")).context["cards"]
    assert [c["name"] for c in default] == ["beta Hall", "Alpha Hall", "Gamma Hall"]

    by_name = client.get(reverse("saved"), {"sort": "name"}).context["cards"]
    assert [c["name"] for c in by_name] == ["Alpha Hall", "beta Hall", "Gamma Hall"]


@pytest.mark.django_db
def test_resource_card_shows_signal_and_newest_tip_but_never_expired_tips_or_authors(client):
    user = _user()
    author = _user("tipauthor_zq")
    resource = _resource(building=_building())
    _save(user, resource)
    now = timezone.now()
    availability = Tip.objects.create(
        user=author,
        tip_type=Tip.TipType.AVAILABILITY,
        availability_signal=Tip.AvailabilitySignal.FULL,
        resource=resource,
        expires_at=now + datetime.timedelta(hours=2),
    )
    heads_up = Tip.objects.create(
        user=author,
        tip_type=Tip.TipType.HEADS_UP,
        text="Elevator out",
        resource=resource,
        expires_at=now + datetime.timedelta(hours=2),
    )
    expired = Tip.objects.create(
        user=author,
        tip_type=Tip.TipType.ISSUE,
        text="Old expired news",
        resource=resource,
        expires_at=now + datetime.timedelta(hours=2),
    )
    # The heads-up is the newest live tip; the availability signal is older
    # but still drives the pill; the expired one is newest of all but dead.
    Tip.objects.filter(pk=availability.pk).update(created_at=now - datetime.timedelta(minutes=10))
    Tip.objects.filter(pk=heads_up.pk).update(created_at=now - datetime.timedelta(minutes=5))
    Tip.objects.filter(pk=expired.pk).update(
        created_at=now - datetime.timedelta(minutes=1),
        expires_at=now - datetime.timedelta(seconds=1),
    )
    client.force_login(user)

    content = _main(client.get(reverse("saved")).content.decode())

    assert '<span class="cc-rd-pill cc-rd-pill--warn">Full</span>' in content
    assert "Elevator out" in content
    assert ">Heads up</span>" in content
    assert "Old expired news" not in content
    assert "tipauthor_zq" not in content


@pytest.mark.django_db
def test_long_tip_text_is_cut_at_90_characters():
    user = _user()
    building = _building()
    _save(user, building)
    Tip.objects.create(
        user=_user("other"), tip_type=Tip.TipType.RECOMMENDATION, text="x" * 200, building=building
    )
    card = saved_cards(user, at=timezone.now())["cards"][0]
    assert len(card["newest_tip"]["text"]) == 90
    assert card["newest_tip"]["text"].endswith("…")
    assert "author" not in card["newest_tip"] and "user" not in card["newest_tip"]


@pytest.mark.django_db
def test_untracked_parking_says_so_without_a_simulated_number():
    user = _user()
    _save(user, _parking(total=None, occupied=0))
    card = saved_cards(user, at=timezone.now())["cards"][0]
    assert card["status"] == [{"text": "Availability not tracked", "tone": "mute"}]


@pytest.mark.django_db
def test_remove_form_unsaves_and_returns_to_the_same_filtered_url(client):
    user = _user()
    _building_, _resource_, parking = _three(user)
    client.force_login(user)
    page = client.get(reverse("saved"), {"type": "parking", "sort": "name"}).content.decode()
    assert f'aria-label="Remove {parking.name} from Saved"' in page
    assert 'name="next" value="/saved/?type=parking&amp;sort=name"' in page

    response = client.post(
        reverse("favorite_toggle"),
        {
            "target_type": "parking",
            "target_id": parking.pk,
            "next": "/saved/?type=parking&sort=name",
        },
    )

    assert response.status_code == 302
    assert response.url == "/saved/?type=parking&sort=name"
    assert not Favorite.objects.filter(user=user, target_type="parking").exists()


@pytest.mark.django_db
def test_saved_never_shows_structured_open_close_times_or_scores(client):
    hours = {
        "typical_open_time": datetime.time(7, 17),
        "typical_close_time": datetime.time(22, 43),
    }
    user = _user()
    building = _building(**hours)
    _save(user, building)
    _save(user, _resource(building=building, **hours))
    client.force_login(user)
    content = client.get(reverse("saved")).content.decode()
    for fragment in ("7:17", "07:17", "22:43", "10:43", "score", "Score"):
        assert fragment not in content, fragment


@pytest.mark.django_db
def test_map_points_carry_only_name_url_coordinates_and_kind(client):
    user = _user()
    _three(user)
    client.force_login(user)
    points = client.get(reverse("saved")).context["map_points"]
    assert len(points) == 3
    assert all(set(p) == {"name", "url", "lat", "lng", "kind"} for p in points)


@pytest.mark.django_db
def test_ten_saved_places_render_in_a_bounded_number_of_queries(
    client, django_assert_max_num_queries
):
    user = _user()
    category = Category.objects.create(name="Rest", icon_key="armchair", rank_tier=1)
    for i in range(4):
        building = _building(f"Hall {i}", str(i))
        _save(user, building)
        resource = _resource(f"Lounge {i}", building=building, floor="1")
        resource.categories.add(category)
        _save(user, resource)
    _save(user, _parking("Deck A"))
    _save(user, _parking("Deck B"))
    client.force_login(user)
    with django_assert_max_num_queries(25):
        assert client.get(reverse("saved")).status_code == 200


@pytest.mark.django_db
def test_icon_tone_follows_the_first_category():
    user = _user()
    resource = _resource()
    resource.categories.add(
        Category.objects.create(name="Quiet Study", icon_key="books", rank_tier=3)
    )
    _save(user, resource)
    card = saved_cards(user, at=timezone.now())["cards"][0]
    assert card["icon_tone"] == "quiet"
    assert card["subtitle"] == "Outdoors"


# --- redesign.css and the page's assets ---------------------------------------


def _redesign_css():
    return (Path(settings.BASE_DIR) / "static" / "css" / "redesign.css").read_text(encoding="utf-8")


def test_redesign_css_has_no_hex_colour_outside_the_alias_block():
    source = _redesign_css()
    start = source.index("/* rd-alias-block:start */")
    end = source.index("/* rd-alias-block:end */")
    outside = source[:start] + source[end:]
    assert re.findall(r"#[0-9a-fA-F]{3,8}\b", outside) == []
    lowered = outside.lower()
    assert "#fff" not in lowered
    assert re.findall(r"(?<![-\w])white(?![-\w])", lowered) == []


def test_redesign_css_aliases_fall_back_to_cc_css_values_and_define_no_bare_tokens():
    source = _redesign_css()
    block = source[
        source.index("/* rd-alias-block:start */") : source.index("/* rd-alias-block:end */")
    ]
    assert "--rd-rest: var(--rest, #2A7048);" in block
    assert "--rd-rest: var(--rest, #62BC85);" in block
    # Only --rd-* custom properties are defined, so 19a's tokens never fight ours.
    defined = re.findall(r"(--[a-z0-9-]+)\s*:", source)
    assert defined and all(name.startswith("--rd-") for name in defined)


@pytest.mark.django_db
def test_saved_page_loads_redesign_css(client):
    client.force_login(_user())
    head = client.get(reverse("saved")).content.decode().split("</head>")[0]
    assert "css/redesign.css" in head


def test_saved_map_js_uses_leaflet_tokens_and_no_geolocation():
    js = (Path(settings.BASE_DIR) / "static" / "resources" / "saved-map.js").read_text(
        encoding="utf-8"
    )
    assert "cc-saved-map-data" in js
    assert "circleMarker" in js
    assert "maxZoom: 17" in js
    assert "navigator.geolocation" not in js

"""Phase 20d: the "Not full" filter (?hide_full=1) and the crowd dot, from one source. A resource whose
newest live availability tip says full is hidden; one with no signal, or only an expired or resolved one,
stays; a parking lot with no space left is hidden. Ranking, the filter and the dot read the same tips.
"""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from resources import crowd
from resources.models import ParkingFacility
from resources.parking_display import parking_availability
from resources.ranking import AVAILABILITY_BONUS, rank_resources
from resources.test_phase20d_crowd import building, entry, resource, signal
from resources.tests import _map_js_code, _map_payload_from
from resources.tips import latest_signals

pytestmark = pytest.mark.django_db
User = get_user_model()


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def author():
    return User.objects.create_user("signaller", password="pw")


def page(client, **params):
    response = client.get(reverse("map"), params)
    assert response.status_code == 200
    return response


def listed(client, **params):
    """The names in the no-JavaScript list, in order."""
    html = page(client, **params).content.decode()
    block = html[html.index('<div class="cc-fallback">') :]
    block = block[: block.index("</ul>")] if "</ul>" in block else block
    import re

    return re.findall(r'class="cc-item-name">([^<]+)</span>', block)


def expired():
    return {"expires_at": timezone.now() - timedelta(minutes=1)}


@pytest.fixture
def places(author):
    """Five resources: full, empty, moderate, no signal, and one whose full tip has expired."""
    b = building("Atkins")
    made = {
        "full": resource(b, "Full Room"),
        "empty": resource(b, "Quiet Room"),
        "moderate": resource(b, "Middling Room"),
        "unknown": resource(b, "Unknown Room"),
        "old_full": resource(b, "Was Full Room"),
    }
    signal(author, "full", resource=made["full"])
    signal(author, "empty", resource=made["empty"])
    signal(author, "moderate", resource=made["moderate"])
    signal(author, "full", resource=made["old_full"], **expired())
    made["building"] = b
    return made


# ---- the filter on the page --------------------------------------------------------------------


def test_off_by_default_every_place_is_listed(client, places):
    assert {"Full Room", "Quiet Room", "Middling Room", "Unknown Room", "Was Full Room"} <= set(
        listed(client)
    )


def test_hide_full_hides_full_keeps_unknown_and_ignores_expired(client, places):
    shown = listed(client, hide_full="1")
    assert "Full Room" not in shown
    assert {"Quiet Room", "Middling Room", "Unknown Room", "Was Full Room"} <= set(shown)


def test_a_resolved_full_tip_does_not_hide_a_place(client, author):
    r = resource(building(), "Resolved Room")
    tip = signal(author, "full", resource=r)
    tip.status = "resolved"
    tip.save()
    assert "Resolved Room" in listed(client, hide_full="1")


def test_the_newest_live_signal_decides(client, author):
    now_full = resource(building(), "Now Full")
    now_free = resource(building(), "Now Free")
    signal(author, "empty", resource=now_full, minutes_ago=30)
    signal(author, "full", resource=now_full, minutes_ago=5)
    signal(author, "full", resource=now_free, minutes_ago=30)
    signal(author, "empty", resource=now_free, minutes_ago=5)
    shown = listed(client, hide_full="1")
    assert "Now Full" not in shown and "Now Free" in shown


def test_a_building_reported_full_by_its_own_tip_is_hidden_but_a_room_tip_does_not_hide_it(
    client, author
):
    full_building = building("Full Hall")
    room_building = building("Busy Room Hall")
    room = resource(room_building, "Packed Room")
    signal(author, "full", building=full_building)
    signal(author, "full", building=room_building, resource=room)
    shown = listed(client, hide_full="1")
    assert "Full Hall" not in shown and "Busy Room Hall" in shown and "Packed Room" not in shown


@pytest.mark.parametrize("param", [{"hide_full": "1"}, {"notfull": "1"}])
def test_the_older_notfull_link_still_works(client, places, param):
    assert "Full Room" not in listed(client, **param)


@pytest.mark.parametrize("off", ["", "0", "true", "yes", "2", "on"])
def test_anything_but_1_is_off(client, places, off):
    assert "Full Room" in listed(client, hide_full=off)


def test_it_combines_with_the_search(client, places):
    assert listed(client, q="room", hide_full="1") == sorted(
        ["Middling Room", "Quiet Room", "Unknown Room", "Was Full Room"], key=str.lower
    )
    assert listed(client, q="full", hide_full="1") == ["Was Full Room"]
    assert listed(client, q="nothing like this", hide_full="1") == []


def test_the_payload_keeps_every_place_and_says_whether_the_filter_is_on(client, places):
    on = _map_payload_from(page(client, hide_full="1"))
    off = _map_payload_from(page(client))
    assert on["hide_full"] is True and off["hide_full"] is False
    ids = {r["id"] for r in on["resources"]}
    assert places["full"].id in ids  # map.js filters from this, so a chip can be turned off again


# ---- the chip: a link on and off, URL round trip -----------------------------------------------


def test_off_there_is_a_link_that_adds_the_parameter(client, places):
    html = page(client).content.decode()
    assert f'href="{reverse("map")}?hide_full=1">Not full</a>' in html
    assert "cc-chip--removable" not in html.split('class="cc-fallback"')[1]


def test_on_there_is_a_removable_chip_that_takes_the_parameter_off(client, places):
    html = page(client, hide_full="1").content.decode()
    fallback = html.split('class="cc-fallback"')[1]
    assert (
        f'class="cc-chip cc-chip--removable" href="{reverse("map")}" aria-label="Remove the Not full filter"'
        in fallback
    )
    assert "Places reported full are hidden." in fallback


def test_the_chip_links_keep_the_search_text_and_round_trip(client, places):
    on = page(client, q="room").content.decode()
    assert f'href="{reverse("map")}?q=room&amp;hide_full=1">Not full</a>' in on
    back = page(client, q="room", hide_full="1").content.decode()
    assert f'href="{reverse("map")}?q=room" aria-label="Remove the Not full filter"' in back


def test_searching_with_the_filter_on_keeps_it_on(client, places):
    html = page(client, hide_full="1").content.decode()
    assert '<input type="hidden" name="hide_full" value="1">' in html
    assert '<input type="hidden" name="hide_full"' not in page(client).content.decode()


def test_when_nothing_is_left_the_page_says_so_and_offers_everything(client, author):
    only = resource(building(), "Only Room")
    signal(author, "full", resource=only)
    html = page(client, q="Only Room", hide_full="1").content.decode()
    assert "No places match “Only Room” that are not reported full." in html
    assert f'href="{reverse("map")}">Show all places</a>' in html


# ---- Near Me -------------------------------------------------------------------------------------


def near(client, **params):
    params = {"lat": "35.3", "lng": "-80.7", **params}
    response = client.get(reverse("near_me"), params)
    assert response.status_code == 200
    return [row["name"] for row in response.json()["results"]]


def test_near_me_leaves_out_full_resources_when_asked_and_keeps_the_rest(client, places):
    everyone = near(client)
    assert "Full Room" in everyone
    filtered = near(client, hide_full="1")
    assert "Full Room" not in filtered
    assert {"Quiet Room", "Middling Room", "Unknown Room", "Was Full Room"} <= set(filtered)
    assert filtered == [name for name in everyone if name != "Full Room"]  # same order, one fewer


def test_near_me_combines_the_filter_with_a_category(client, places):
    from resources.models import Category

    cat = Category.objects.create(name="Study Spot")
    for key in ("full", "empty"):
        places[key].categories.add(cat)
    assert set(near(client, category=cat.id)) == {"Full Room", "Quiet Room"}
    assert near(client, category=cat.id, hide_full="1") == ["Quiet Room"]


def test_near_me_only_filters_on_exactly_1(client, places):
    for off in ("", "0", "true"):
        assert "Full Room" in near(client, hide_full=off)


def test_ranking_can_hide_full_directly(places):
    ranked = {r.resource.name for r in rank_resources(35.3, -80.7, hide_full=True)}
    assert "Full Room" not in ranked and "Unknown Room" in ranked
    assert "Full Room" in {r.resource.name for r in rank_resources(35.3, -80.7)}


# ---- one source ------------------------------------------------------------------------------------


def test_ranking_the_payload_and_the_filter_agree_about_which_places_are_full(
    client, places, author
):
    # An older full under a newer empty, two tips at the very same moment, and a lone building.
    tied = resource(places["building"], "Tied Room")
    at = timezone.now() - timedelta(minutes=3)
    first = signal(author, "empty", resource=tied)
    second = signal(author, "full", resource=tied)
    type(first).objects.filter(pk__in=[first.pk, second.pk]).update(created_at=at)
    flip = resource(places["building"], "Flip Room")
    signal(author, "full", resource=flip, minutes_ago=20)
    signal(author, "empty", resource=flip, minutes_ago=2)

    ranked_full = {r.resource.name for r in rank_resources(35.3, -80.7) if r.availability == "full"}
    payload = _map_payload_from(page(client))
    payload_full = {r["name"] for r in payload["resources"] if r["crowd"] == "full"}
    hidden = {r.name for r in [places["full"], tied, flip]} - set(listed(client, hide_full="1"))
    assert ranked_full == payload_full == hidden == {"Full Room", "Tied Room"}


def test_latest_signals_tie_goes_to_the_later_row_like_the_map(author):
    r = resource(building(), "Tie Room")
    one, two = signal(author, "empty", resource=r), signal(author, "full", resource=r)
    at = timezone.now() - timedelta(minutes=1)
    type(one).objects.filter(pk__in=[one.pk, two.pk]).update(created_at=at)
    assert latest_signals([r.id])[r.id][0] == "full"


def test_the_ranking_bonus_still_has_its_three_levels():
    assert AVAILABILITY_BONUS == {"empty": 5, "moderate": 0, "full": -8}


def test_crowd_live_signals_ignores_expired_and_resolved_tips(places, author):
    by_resource, by_building = crowd.live_signals()
    assert places["full"].id in by_resource and places["old_full"].id not in by_resource
    assert by_building == {}


# ---- the dot ------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "level,label",
    [("empty", "Quiet"), ("moderate", "Moderate"), ("full", "Busy")],
)
def test_the_words_for_each_level(level, label):
    assert crowd.crowd_label(level) == label
    info = crowd.crowd_info(level, age_minutes=7)
    assert info == {"level": level, "label": label, "name": f"Crowding: {label}", "age_minutes": 7}


@pytest.mark.parametrize("nothing", [None, "", "unknown", "FULL"])
def test_no_signal_means_no_dot(nothing):
    assert crowd.crowd_label(nothing) is None and crowd.crowd_info(nothing) is None


def test_the_payload_carries_the_words_with_the_level(client, places):
    for key, label in (("full", "Busy"), ("empty", "Quiet"), ("moderate", "Moderate")):
        row = entry(client, "resources", places[key])
        assert (row["crowd"], row["crowd_label"]) == (key, label)
    unknown = entry(client, "resources", places["unknown"])
    assert unknown["crowd"] is None and unknown["crowd_label"] is None


def test_the_list_rows_carry_the_dot_with_its_word_and_no_dot_without_a_signal(client, places):
    html = page(client).content.decode()

    def row(name):
        start = html.index(f">{name}</span>")
        return html[start : html.index("</li>", start)]

    full = row("Full Room")
    assert 'cc-crowd-dot cc-crowd-dot--full" aria-hidden="true"' in full
    assert '<span class="cc-visually-hidden">Crowding: </span>Busy' in full
    quiet = row("Quiet Room")
    assert "cc-crowd-dot--empty" in quiet and "Crowding: </span>Quiet" in quiet
    assert "cc-crowd" not in row("Unknown Room")
    assert "cc-crowd" not in row("Was Full Room")  # its full tip expired: no dot


def get_detail(client, name, obj):
    return client.get(reverse(name, args=[obj.pk])).content.decode()


@pytest.mark.parametrize(
    "level,label", [("empty", "Quiet"), ("moderate", "Moderate"), ("full", "Busy")]
)
def test_the_resource_header_has_the_dot_and_the_word(client, author, level, label):
    r = resource(building(), "Header Room")
    signal(author, level, resource=r)
    html = get_detail(client, "resource_detail", r)
    head = html[html.index('class="cc-resource-head"') : html.index("</header>")]
    assert f'cc-crowd-dot cc-crowd-dot--{level}" aria-hidden="true"' in head
    assert f'<span class="cc-visually-hidden">Crowding: </span>{label}' in head
    assert f"{label} right now" in html  # the banner below uses the same word


def test_no_dot_in_the_header_without_a_live_signal(client, author):
    r = resource(building(), "Silent Room")
    assert "cc-crowd" not in get_detail(client, "resource_detail", r)
    signal(author, "full", resource=r, **expired())
    assert "cc-crowd" not in get_detail(client, "resource_detail", r)


def test_the_building_header_uses_the_buildings_own_tip_only(client, author):
    b = building("Dot Hall")
    room = resource(b, "Dot Room")
    signal(author, "full", building=b, resource=room)
    assert "cc-crowd-dot" not in get_detail(client, "building_detail", b)
    signal(author, "empty", building=b)
    html = get_detail(client, "building_detail", b)
    head = html[html.index('class="cc-resource-head"') : html.index("</header>")]
    assert "cc-crowd-dot--empty" in head and "Quiet" in head


# ---- parking -------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "total,occupied,full",
    [(100, 100, True), (100, 150, True), (100, 99, False), (100, 95, False), (100, 10, False)],
)
def test_a_lot_is_full_only_when_no_space_is_free(total, occupied, full):
    info = parking_availability(total, occupied)
    assert info["full"] is full and crowd.parking_is_full(info) is full


def test_an_untracked_lot_is_never_full():
    assert crowd.parking_is_full(parking_availability(None, 0)) is False
    assert crowd.parking_is_full(parking_availability(0, 0)) is False
    assert crowd.parking_is_full(None) is False


def test_the_payload_marks_a_full_lot(client):
    lot = ParkingFacility.objects.create(
        name="Lot 9",
        facility_type="lot",
        permit_type="student",
        total_spaces=50,
        occupied_spaces=50,
        latitude=Decimal("35.31"),
        longitude=Decimal("-80.73"),
    )
    row = entry(client, "parking", lot)
    assert row["availability"]["full"] is True and row["availability"]["level"] == "nearly_full"


def test_map_js_hides_a_full_lot_and_a_full_place_and_filters_near_me():
    code = _map_js_code()
    assert "place.availability && place.availability.full" in code
    pins = code[code.index("function refreshPins") : code.index('map.on("zoomend"')]
    assert "notFullOk(p)" in pins and "notFullOk(b)" in pins and "notFullOk(r)" in pins
    near_block = code[code.index("var shown = nearMe.results.filter") :][:260]
    assert "notFullOk(r)" in near_block


def test_map_js_starts_from_the_url_and_the_chip_names_what_it_removes():
    code = _map_js_code()
    assert 'urlParams.has("hide_full")' in code and 'params.set("hide_full", "1")' in code
    assert "Remove this filter" in code and "cc-chip--removable" in code
    assert 'el("span", { className: "cc-visually-hidden" }, ["Crowding: "])' in code
    assert "function crowdTag" in code and "crowdTag(r)," in code

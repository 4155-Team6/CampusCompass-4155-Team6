"""Phase 19e: Explore as a full-page map with a floating search card, saved Near me list, hover
card and place panel (docs/redesign/Explore-Map-A and Explore-Map-Phone). The behaviour that
needs a browser (hover, focus, localStorage) is checked in the real-browser run; what is
testable without one is here: the markup, the payload, and the shipped JS and CSS sources."""

import json
import re
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from resources.models import Building, Resource, Tip, TipVote
from resources.tip_display import MAP_TIPS_SHOWN, tips_by_place
from resources.views import MAP_FALLBACK_SHOWN, map_fallback_places

ROOT = Path(settings.BASE_DIR)
MAP_JS = (ROOT / "static" / "resources" / "map.js").read_text("utf-8")
MAP_CSS = (ROOT / "static" / "css" / "map.css").read_text("utf-8")


def code_only(source):
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.S)
    return re.sub(r"^\s*//.*$", "", source, flags=re.M)


JS = code_only(MAP_JS)


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def block(css, header):
    open_at = css.index("{", css.index(header))
    depth, i = 1, open_at + 1
    while depth:
        depth += {"{": 1, "}": -1}.get(css[i], 0)
        i += 1
    return css[open_at + 1 : i - 1]


def function_body(name, until):
    return JS[JS.index(f"function {name}") : JS.index(f"function {until}")]


def page(client, **params):
    return client.get(reverse("map"), params)


def payload_of(response):
    match = re.search(
        r'<script id="cc-map-data" type="application/json">(.*?)</script>',
        response.content.decode(),
        re.S,
    )
    return json.loads(match.group(1))


def make_building(name="Atkins", number="0004"):
    return Building.objects.create(
        name=name,
        campus_number=number,
        latitude=Decimal("35.305808"),
        longitude=Decimal("-80.732184"),
        building_type="academic",
    )


def make_resource(name="Lobby seating", building=None):
    return Resource.objects.create(
        name=name,
        building=building,
        latitude=Decimal("35.3058"),
        longitude=Decimal("-80.7321"),
    )


def make_user(name="tipper"):
    return get_user_model().objects.create_user(username=name)


# --- the page's markup -------------------------------------------------------------


@pytest.mark.django_db
def test_the_page_has_the_map_the_floating_card_the_controls_the_hover_card_and_the_panel(client):
    content = page(client).content.decode()
    for marker in (
        'id="cc-map"',
        'id="cc-float"',
        'id="cc-search"',
        'id="cc-chips"',
        'id="cc-nearme"',
        'id="cc-results"',
        'id="cc-near-me"',
        'id="cc-zoom-in"',
        'id="cc-zoom-out"',
        'id="cc-recenter"',
        'id="cc-hover"',
        'id="cc-sheet"',
    ):
        assert marker in content, marker
    assert '<div id="cc-map-empty" class="cc-map-empty" role="status" hidden></div>' in content
    # The panel and hover card start hidden: details appear only when asked for.
    assert re.search(r'<aside id="cc-sheet"[^>]*\shidden', content)
    assert re.search(r'<div id="cc-hover"[^>]*\shidden', content)


@pytest.mark.django_db
def test_keyboard_order_puts_search_and_controls_before_the_map_pins(client):
    """Found in the browser: with the map first in the page, Tab went through every pin
    before reaching the search box. DOM order is keyboard order, CSS does the layering."""
    content = page(client).content.decode()
    for early in ('id="cc-float"', 'id="cc-near-me"', 'id="cc-zoom-in"'):
        assert content.index(early) < content.index('id="cc-map"'), early
    assert content.index('id="cc-map"') < content.index('id="cc-sheet"')


@pytest.mark.django_db
def test_near_me_updates_are_announced_through_a_live_region(client):
    content = page(client).content.decode()
    status = re.search(r'<p id="cc-nearme-status"[^>]*>', content).group(0)
    assert 'aria-live="polite"' in status and 'role="status"' in status
    # outside the hidden list, so it still announces while the list is collapsed or empty
    assert content.index('id="cc-nearme-status"') < content.index('id="cc-nearme"')


@pytest.mark.django_db
def test_javascript_only_controls_are_marked_so_css_hides_them_without_javascript(client):
    content = page(client).content.decode()
    for control in ('id="cc-near-me"', 'class="cc-zoom cc-needs-js"'):
        assert control in content
    assert re.search(r'id="cc-near-me" class="cc-near-me cc-needs-js"', content)
    assert "display: none;" in block(MAP_CSS, ".cc-needs-js {")
    assert "display: none;" in block(MAP_CSS, ".cc-js .cc-fallback,")
    assert 'document.body.classList.add("cc-js")' in JS


# --- JavaScript-off fallback ------------------------------------------------------------


@pytest.mark.django_db
def test_without_javascript_the_card_lists_places_that_open_their_detail_pages(client):
    building = make_building()
    resource = make_resource(building=building)
    content = page(client).content.decode()
    fallback = content[content.index('class="cc-fallback"') :][:2500]
    assert f'href="{reverse("building_detail", args=[building.pk])}"' in fallback
    assert f'href="{reverse("resource_detail", args=[resource.pk])}"' in fallback
    assert "needs JavaScript" in fallback


@pytest.mark.django_db
def test_the_search_form_reloads_the_page_with_q_and_narrows_the_list(client):
    make_building("Atkins")
    make_building("Woodward Hall", "0025")
    content = page(client, q="wood").content.decode()
    assert '<form class="cc-searchform" method="get" action="/map/">' in content
    assert 'name="q" value="wood"' in content
    fallback = content[content.index('class="cc-fallback"') :]
    assert "Woodward Hall" in fallback and "Atkins" not in fallback.split("</div>")[0]


@pytest.mark.django_db
def test_a_search_with_no_match_says_so_and_offers_the_whole_list(client):
    make_building("Atkins")
    content = page(client, q="zzzz").content.decode()
    assert "No places match" in content and "Show all places" in content


@pytest.mark.django_db
def test_the_fallback_query_is_escaped(client):
    content = page(client, q='"><script>alert(1)</script>').content.decode()
    assert "<script>alert(1)</script>" not in content


def test_the_fallback_list_is_capped_and_in_name_order():
    payload = {
        "buildings": [
            {"id": i, "name": f"B{i:03}", "campus_number": str(i)}
            for i in range(MAP_FALLBACK_SHOWN + 20, 0, -1)
        ],
        "resources": [],
    }
    places = map_fallback_places(payload, "")
    assert len(places) == MAP_FALLBACK_SHOWN
    assert [p["name"] for p in places] == sorted(p["name"] for p in places)


# --- the payload -----------------------------------------------------------------------


@pytest.mark.django_db
def test_the_payload_keeps_every_existing_key_and_adds_only_tips(client):
    building = make_building()
    make_resource(building=building)
    payload = payload_of(page(client))
    assert {"categories", "buildings", "resources", "parking", "events", "access_as_of"} <= set(
        payload
    )
    assert {
        "id",
        "name",
        "campus_number",
        "building_type",
        "hours",
        "description",
        "lat",
        "lng",
        "is_favorited",
        "tip_count",
        "top_tip_type",
        "directions",
        "access",
    } <= set(payload["buildings"][0])
    assert {"id", "name", "building_id", "category_ids", "floor", "hours", "directions"} <= set(
        payload["resources"][0]
    )
    assert payload["buildings"][0]["tips"] == []
    assert payload["resources"][0]["tips"] == []


@pytest.mark.django_db
def test_the_payload_carries_the_newest_few_active_tips_per_place_in_one_query(client):
    building = make_building()
    resource = make_resource(building=building)
    author = make_user()
    for number in range(MAP_TIPS_SHOWN + 2):
        Tip.objects.create(
            user=author, building=building, tip_type="heads_up", text=f"Heads-up {number}"
        )
    Tip.objects.create(user=author, resource=resource, tip_type="issue", text="Broken")
    with CaptureQueriesContext(connection) as many:
        payload = payload_of(page(client))
    Tip.objects.all().delete()
    Tip.objects.create(user=author, building=building, tip_type="heads_up", text="One")
    with CaptureQueriesContext(connection) as one:
        page(client)
    assert len(many) == len(one)  # the tips cost one query, however many there are
    shown = payload["buildings"][0]
    assert shown["tip_count"] == MAP_TIPS_SHOWN + 2  # the badge still counts every active tip
    assert [t["text"] for t in shown["tips"]] == [
        f"Heads-up {n}" for n in range(MAP_TIPS_SHOWN + 1, 1, -1)
    ]
    assert payload["resources"][0]["tips"][0]["text"] == "Broken"
    assert payload["resources"][0]["tips"][0]["label"] == "Issue"


@pytest.mark.django_db
def test_tips_by_place_leaves_out_expired_and_resolved_tips_and_counts_confirms():
    building = make_building()
    author, voter = make_user("author"), make_user("voter")
    live = Tip.objects.create(user=author, building=building, tip_type="heads_up", text="Live")
    Tip.objects.create(
        user=author,
        building=building,
        tip_type="heads_up",
        text="Expired",
        expires_at=timezone.now() - timedelta(hours=1),
    )
    Tip.objects.create(
        user=author, building=building, tip_type="heads_up", text="Gone", status="resolved"
    )
    TipVote.objects.create(tip=live, user=voter, kind=TipVote.Kind.CONFIRM)
    by_building, by_resource = tips_by_place()
    assert [t["text"] for t in by_building[building.pk]] == ["Live"]
    assert by_building[building.pk][0]["confirm_count"] == 1
    assert by_resource == {}


@pytest.mark.django_db
def test_an_availability_tip_without_text_shows_its_signal():
    building = make_building()
    Tip.objects.create(
        user=make_user(),
        building=building,
        tip_type="availability",
        availability_signal="moderate",
    )
    by_building, _ = tips_by_place()
    assert by_building[building.pk][0]["text"].startswith("Moderate")


# --- the panel, in the JavaScript ------------------------------------------------------


def test_the_building_panel_lists_active_tips_first_then_inside_then_this_week():
    body = function_body("openBuildingPanel", "openParkingPanel")
    tips = body.index("tipsSection(b, href)")
    inside = body.index("insideNodes")
    week = body.index("weekNodes")
    assert tips < body.index('el("section", { className: "cc-panel-section" }, insideNodes)')
    assert body.index('"Inside ("') < body.index('"This week ("')
    final = body[body.index("showPanel(") :]
    assert (
        final.index("tipsSection(b, href)") < final.index("insideNodes") < final.index("weekNodes")
    )
    assert tips and inside and week


def test_every_panel_has_directions_details_and_report_in_one_row():
    for opener, until in (
        ("openResourcePanel", "openBuildingPanel"),
        ("openBuildingPanel", "openParkingPanel"),
    ):
        body = function_body(opener, until)
        assert re.search(r"panelActions\(directionsLinks\(\w\), href, reportLink\(", body), opener
    parking = function_body("openParkingPanel", "refreshOpenPanel")
    assert "panelActions(directionsLinks(p), null, reportLink(" in parking
    actions = function_body("panelActions", "tipsSection")
    assert '"Details"' in actions


def test_the_empty_this_week_text_no_longer_says_events_are_coming_later():
    assert "once club events launch" not in JS
    assert "eventsByBuildingId[b.id]" in function_body("openBuildingPanel", "openParkingPanel")


def test_esc_closes_the_panel_and_the_hover_card():
    esc = JS[JS.index('event.key !== "Escape"') - 120 :][:400]
    assert "hideHover()" in esc and "closeOpenPanel()" in esc


def test_closing_the_panel_returns_focus_to_the_pin_it_came_from():
    body = function_body("closeOpenPanel", "placeFromMarkerNode")
    assert "returnTo.focus(" in body and "focusWasInside" in body
    assert "panel.hidden = true" in body


def test_the_phone_sheet_has_a_button_not_a_gesture_with_aria_expanded():
    head = function_body("panelHead", "panelActions")
    assert '"aria-expanded": String(sheetExpanded)' in head
    assert '"aria-controls": "cc-sheet-body"' in head
    assert "toggleSheet" in head
    assert "touchstart" not in JS and "pointermove" not in JS  # drag-free
    assert "display: none" in block(
        block(MAP_CSS, "@media (max-width: 759px)"), ".cc-sheet--collapsed .cc-sheet-body"
    )
    assert "display: none" in block(MAP_CSS, ".cc-sheet-toggle {")


def test_a_marker_opens_the_panel_by_click_and_resource_pins_no_longer_use_popups():
    assert "r.marker.bindPopup" not in JS
    assert "openResourcePanel(r);" in JS[JS.index("registerMarker(r.marker") :][:200]
    assert JS.count('marker.on("add"') == 1


def test_a_link_can_open_a_place_by_its_hash():
    body = (
        function_body("openFromHash", "refreshPins")
        if "function refreshPins" in JS[JS.index("function openFromHash") :]
        else JS[JS.index("function openFromHash") :][:700]
    )
    assert "(building|resource|parking)" in body
    assert 'window.addEventListener("hashchange", openFromHash)' in JS


# --- the hover card ---------------------------------------------------------------------


def test_the_hover_card_shows_on_hover_and_keyboard_focus_but_not_on_touch():
    assert '"(hover: hover) and (pointer: fine) and (min-width: 760px)"' in JS
    assert 'addEventListener("mouseover"' in JS and 'addEventListener("focusin"' in JS
    focus = JS[JS.index('addEventListener("focusin"') :][:420]
    assert ":focus-visible" in focus  # a tap focuses the pin too, but must open the panel only
    assert "display: none" in block(block(MAP_CSS, "@media (max-width: 759px)"), ".cc-hovercard")


def test_the_hover_card_holds_only_name_pill_hours_and_tip_count():
    body = function_body("showHover", "hideHover")
    assert body.count('el("p"') <= 3
    for allowed in ("place.name", "accessPill(", "accessLine(", "tipCountText("):
        assert allowed in body
    for banned in ("description", "directionsLinks", "starShell", "reportLink"):
        assert banned not in body


def test_hours_are_shown_only_from_published_schedules_never_typical_hours():
    body = function_body("accessLine", "walkMinutesFor")
    assert 'access.basis !== "typical_hours"' in body
    # the wording for each level, and the free-text hours fallback already shown on the pages
    assert "ACCESS_LABELS[access.level]" in body and "place.hours" in body
    assert "typical_open" not in JS and "typical_close" not in JS


def test_the_hover_data_comes_from_the_payload_with_no_requests():
    body = function_body("showHover", "hideHover")
    assert "fetch(" not in body and "XMLHttpRequest" not in body


# --- saved Near me ---------------------------------------------------------------------


def test_near_me_results_are_saved_under_cc_nearme_with_every_storage_access_guarded():
    assert 'var NEAR_ME_KEY = "cc-nearme";' in JS
    for call in ("window.localStorage.getItem(NEAR_ME_KEY)", "window.localStorage.setItem("):
        at = JS.index(call)
        assert JS[:at].rfind("try {") > JS[:at].rfind("}"), call  # inside a try block
    # a blocked store is handled: reading returns nothing, writing returns false
    assert "return false;" in function_body("persistNearMe", "showLocationMarker")
    assert "storageBlocked" in JS and "return null;" in function_body(
        "readSavedNearMe", "persistNearMe"
    )


def test_what_is_saved_is_ids_names_walk_times_status_and_the_time_never_coordinates():
    save = function_body("persistNearMe", "showLocationMarker")
    for field in ("savedAt", "origin", "results", "collapsed"):
        assert field in save
    for banned in ("lat", "lng", "latitude", "longitude", "position"):
        assert banned not in save, banned
    mapped = JS[JS.index("nearMe.results = body.results.map") :][:260]
    assert (
        "id: r.id, name: r.name, walk: r.walk_minutes" in mapped
        and "status: statusText(r)" in mapped
    )


def test_results_older_than_12_hours_are_marked_out_of_date_not_deleted():
    assert "var NEAR_ME_STALE_MS = 12 * 60 * 60 * 1000;" in JS
    render = function_body("renderNearMe", "restoreNearMe")
    assert "NEAR_ME_STALE_MS" in render and "out of date" in render
    assert "removeItem" not in JS  # nothing ever deletes the saved list


def test_the_saved_list_has_refresh_and_hide_with_aria_expanded_and_keeps_data_when_hidden():
    render = function_body("renderNearMe", "restoreNearMe")
    assert '"Refresh"' in render and "refreshNearMe" in render
    assert (
        '"aria-expanded": String(!collapsed)' in render
        and '"aria-controls": "cc-nearme-body"' in render
    )
    assert 'collapsed ? "Show" : "Hide"' in render
    toggle = function_body("toggleNearMeList", "renderNearMe")
    assert "persistNearMe()" in toggle and "results" not in toggle.replace("saved results", "")


def test_the_list_still_works_for_the_session_when_storage_is_blocked():
    assert "nearMe.sessionOnly = !persistNearMe();" in JS
    assert "kept for this visit only" in function_body("renderNearMe", "restoreNearMe")


def test_clicking_a_saved_result_selects_that_place_on_the_map():
    assert "openResourcePanel(r)" in function_body("nearMeItem", "savedTimeText")


def test_the_card_shows_at_most_20_and_follows_the_category_chips():
    render = function_body("renderNearMe", "restoreNearMe")
    assert ".slice(0, NEAR_ME_SHOWN)" in render and "matchesFilter(r)" in render


# --- stylesheet --------------------------------------------------------------------------


def test_the_map_fills_the_page_and_the_card_is_about_440px_at_top_left():
    assert "position: absolute;" in block(MAP_CSS, ".cc-map {") and "inset: 0;" in block(
        MAP_CSS, ".cc-map {"
    )
    card = block(MAP_CSS, ".cc-float {")
    assert "width: min(27.5rem," in card and "top: 1.5rem;" in card and "left: 1.5rem;" in card
    assert "width: 24rem;" in block(MAP_CSS, ".cc-sheet {")


def test_the_new_styles_use_tokens_only():
    start = MAP_CSS.index("Floating search card")
    # the tip badge's white text on its fixed --tip-* fill is older and deliberate (site.css)
    css = MAP_CSS[start:].replace("color: #fff; /* fixed --tip-* fill in both themes */", "")
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", css)


def test_phone_tap_targets_are_at_least_44px():
    for selector in (
        ".cc-icon-btn {",
        ".cc-textbtn {",
        ".cc-rk {",
        ".cc-zoom button {",
        ".cc-more summary {",
        ".cc-event-row {",
    ):
        assert re.search(r"(min-height|height): 2\.75rem", block(MAP_CSS, selector)), selector
    assert re.search(
        r"min-height: 2\.9rem", block(MAP_CSS, "\n.cc-search {")
    )  # input itself is 44px
    assert "min-height: 2.75rem" in block(MAP_CSS, ".cc-panel-section a.cc-link,")
    assert "min-width: 2.75rem" in block(MAP_CSS, ".cc-sheet .cc-star {")
    phone = block(MAP_CSS, "@media (max-width: 759px)")
    assert "min-height: 2.75rem" in block(phone, ".cc-chip {")


def test_the_bottom_sheet_leaves_the_tab_bar_and_the_attribution_visible():
    phone = block(MAP_CSS, "@media (max-width: 759px)")
    assert "var(--cc-nav-height)" in phone  # the app, and so the sheet, stops above the tab bar
    assert "bottom: 2rem;" in block(phone, ".cc-near-me {")  # above Leaflet's attribution
    assert "right: 25rem;" in block(MAP_CSS, ".cc-app--panel .leaflet-bottom.leaflet-right {")


def test_focus_rings_are_drawn_on_pins_and_controls():
    assert "outline: 2px solid var(--accent)" in block(MAP_CSS, ".cc-icon-btn:focus-visible,")
    assert "0 0 0 6px var(--accent)" in block(MAP_CSS, ".cc-marker--selected .cc-pin,")


def test_an_absent_attribute_is_skipped_not_written_as_the_text_null():
    """Found while building the Refresh button: el({disabled: null}) wrote disabled="null",
    which disables the button."""
    assert "if (props[name] == null) return;" in JS


def test_without_leaflet_the_plain_list_stays_up_and_says_why():
    assert 'typeof L === "undefined"' in JS and "The map couldn't load" in JS
    assert JS.index('typeof L === "undefined"') < JS.index('document.getElementById("cc-map-data")')

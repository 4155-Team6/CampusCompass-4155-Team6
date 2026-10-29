"""Phase 19c: the resource page (resources.student_views.resource_detail,
resources.resource_page, templates/resources/resource_detail.html): Active tips
first, tabs as real links, and a side column. Behaviour comes from the code; looks
from docs/redesign/Resource-Detail*.dc.html."""

import itertools
import re
from datetime import time, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from django.conf import settings as django_settings
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from resources.models import (
    Building,
    BuildingAccessWindow,
    Category,
    Club,
    Event,
    Resource,
    Tip,
)
from resources.resource_page import TABS

ROOT = Path(django_settings.BASE_DIR)
SITE = (ROOT / "static" / "css" / "site.css").read_text("utf-8")
MAP_JS = (ROOT / "static" / "resources" / "resource_map.js").read_text("utf-8")
User = get_user_model()
_counter = itertools.count(1)
NY = ZoneInfo("America/New_York")

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def plain_static_files(settings):
    """Render pages without needing a collected staticfiles manifest."""
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def building(**fields):
    fields.setdefault("name", f"Hall {next(_counter)}")
    return Building.objects.create(
        campus_number="9",
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
        building_type="academic",
        **fields,
    )


def resource(name="Lounge", **fields):
    return Resource.objects.create(
        name=name, latitude=Decimal("35.3061"), longitude=Decimal("-80.7322"), **fields
    )


def author():
    return User.objects.create_user(username=f"author{next(_counter)}")


def tip(res, tip_type="issue", **fields):
    return Tip.objects.create(user=author(), resource=res, tip_type=tip_type, **fields)


def url(res, **params):
    return reverse("resource_detail", args=[res.pk]) + (
        "?" + "&".join(f"{k}={v}" for k, v in params.items()) if params else ""
    )


def page(client, res, **params):
    return client.get(url(res, **params)).content.decode()


def main(html):
    return html[html.index("<main>") : html.index("</main>")]


def event(res, start_in=timedelta(days=1), club=None, **fields):
    start = timezone.now() + start_in
    return Event.objects.create(
        club=club,
        resource=res,
        title=fields.pop("title", f"Event {next(_counter)}"),
        start_time=start,
        end_time=start + timedelta(hours=2),
        **fields,
    )


def all_day_windows(bld, level="open"):
    for day in ("weekday", "weekend"):
        BuildingAccessWindow.objects.create(
            building=bld,
            schedule_type="term",
            day_type=day,
            start_time=time(0, 0),
            end_time=time(23, 59, 59),
            access_level=level,
        )


# --- order: Active tips first, then the tabs ------------------------------------------


def test_the_active_tips_card_comes_before_the_tabs_and_after_the_header(client):
    res = resource()
    tip(res, "availability", availability_signal="moderate", text="Seats by the window")
    html = main(page(client, res))
    order = [
        html.index("<h1>"),
        html.index('class="cc-banner'),
        html.index('id="tips"'),
        html.index('class="cc-rows cc-tip-list"'),
        html.index('class="cc-card cc-tabcard"'),
        html.index('class="cc-subtabs"'),
        html.index('class="cc-resource-aside"'),
    ]
    assert order == sorted(order), order


def test_with_no_tips_the_card_is_still_first_and_says_so(client):
    html = main(page(client, resource()))
    assert html.index('id="tips"') < html.index('class="cc-subtabs"')
    assert "No active tips right now." in html
    assert 'class="cc-banner' not in html
    assert (
        'aria-label="1 active tips"' not in html
        and "cc-pill--mute"
        not in html[html.index('id="tips"') : html.index('class="cc-subtabs"')].split("Add a tip")[
            0
        ]
    )


@pytest.mark.parametrize("tab", [*TABS, "nonsense", ""])
def test_the_tips_card_comes_first_on_every_tab(client, tab):
    html = main(page(client, resource(), tab=tab))
    assert html.index('id="tips"') < html.index('id="tabs"')


# --- the tips: active only, the card's pieces ------------------------------------------


def test_expired_and_resolved_tips_are_not_in_the_card(client):
    res = resource()
    tip(res, text="Live issue")
    tip(res, text="Old news", expires_at=timezone.now() - timedelta(minutes=1))
    tip(res, text="Already fixed", status=Tip.Status.RESOLVED)
    html = main(page(client, res))
    assert "Live issue" in html and "Old news" not in html and "Already fixed" not in html


def test_each_tip_row_has_the_vote_controls_a_type_pill_the_age_and_the_expiry(client):
    res = resource()
    client.force_login(author())
    tip(res, "heads_up", text="Closed Thursday", expires_at=timezone.now() + timedelta(days=3))
    html = main(page(client, res))
    row = html[html.index('<ul class="cc-rows cc-tip-list">') :]
    assert 'class="cc-tip-badge cc-tip-badge--heads_up">Heads up<' in row
    assert "Closed Thursday" in row and " ago" in row
    assert re.search(r"expires in (2|3)\s+days", row)  # Django joins them with a no-break space
    for label in (
        'aria-label="Still true (0 confirmed)"',
        'aria-label="No longer true (0 marked resolved)"',
    ):
        assert label in row  # the accessible name contains the visible text


def test_a_tip_that_never_expires_shows_no_expiry(client):
    res = resource()
    tip(res, text="Evergreen", expires_at=None)
    row = main(page(client, res))
    row = row[row.index("Evergreen") :][:300]
    assert "expires" not in row


def test_the_count_pill_counts_every_active_tip_not_just_the_filtered_ones(client):
    res = resource()
    tip(res, "issue", text="One")
    tip(res, "heads_up", text="Two")
    tip(res, "recommendation", text="Three")
    tip(res, "issue", text="Gone", status=Tip.Status.RESOLVED)
    assert 'aria-label="3 active tips">3</span>' in page(client, res)
    filtered = page(client, res, type="issue")
    assert 'aria-label="3 active tips">3</span>' in filtered  # still the total
    assert filtered.count("cc-tip-badge--") >= 1 and "Two" not in main(filtered)


def test_a_full_page_of_tips_shows_ten_plus(client):
    res = resource()
    for i in range(11):
        tip(res, text=f"Tip {i}")
    assert 'aria-label="10 or more active tips">10+</span>' in page(client, res)


# --- the availability banner --------------------------------------------------------------


def test_the_banner_shows_the_newest_live_availability_tip(client):
    res = resource()
    older = tip(res, "availability", availability_signal="full", text="Packed")
    Tip.objects.filter(pk=older.pk).update(created_at=timezone.now() - timedelta(hours=1))
    tip(res, "availability", availability_signal="empty", text="Plenty of room")
    banner = main(page(client, res))
    banner = banner[banner.index('class="cc-banner') : banner.index('id="tips"')]
    assert "Quiet right now" in banner and "cc-banner--rest" in banner
    assert "Last reported" in banner and "Plenty of room" in banner and "Packed" not in banner


@pytest.mark.parametrize(
    "signal,tone,label",
    [("empty", "rest", "Quiet"), ("moderate", "food", "Moderate"), ("full", "warn", "Busy")],
)
def test_the_banner_tone_follows_the_signal(client, signal, tone, label):
    res = resource()
    tip(res, "availability", availability_signal=signal)
    html = main(page(client, res))
    assert f"cc-banner--{tone}" in html and f"{label} right now" in html


def test_no_banner_without_a_live_availability_tip(client):
    res = resource()
    tip(res, "issue", text="Broken outlet")
    tip(
        res,
        "availability",
        availability_signal="full",
        expires_at=timezone.now() - timedelta(minutes=5),
    )
    tip(res, "availability", availability_signal="full", status=Tip.Status.RESOLVED)
    assert 'class="cc-banner' not in page(client, res)


def test_the_banner_survives_a_type_filter_that_hides_availability_tips(client):
    res = resource()
    tip(res, "availability", availability_signal="moderate")
    tip(res, "issue", text="Broken outlet")
    html = main(page(client, res, type="issue"))
    assert "Moderate right now" in html and "Broken outlet" in html


# --- the Add a tip entry point ----------------------------------------------------------------


def test_add_a_tip_is_a_native_disclosure_inside_the_card_for_signed_in_students(client):
    res = resource()
    client.force_login(author())
    html = main(page(client, res))
    card = html[html.index('class="cc-card cc-tipcard"') : html.index('id="tabs"')]
    assert '<details class="cc-add-tip" id="add-tip">' in card  # closed by default
    assert re.search(r"<summary[^>]*>.*?Add a tip</summary>", card, re.S)
    assert f'<form method="post" action="{reverse("submit_tip", args=[res.pk])}"' in card
    assert "Tips are anonymous" in card


def test_the_disclosure_opens_by_itself_when_a_submitted_tip_has_errors(client):
    res = resource()
    client.force_login(author())
    response = client.post(
        reverse("submit_tip", args=[res.pk]), {"tip_type": "availability", "expiry": "default"}
    )
    assert response.status_code == 200
    assert '<details class="cc-add-tip" id="add-tip" open>' in response.content.decode()


def test_signed_out_visitors_get_a_sign_in_link_instead_of_the_form(client):
    html = main(page(client, resource()))
    assert "Sign in</a> to add a tip." in html
    assert "<form" not in html and "<details" not in html


# --- tabs ---------------------------------------------------------------------------------------


def current_tabs_nav(html):
    start = html.index('<nav class="cc-subtabs"')
    return html[start : html.index("</nav>", start)]


def current_tabs(html):
    nav = html[
        html.index('<nav class="cc-subtabs"') : html.index(
            "</nav>", html.index('class="cc-subtabs"')
        )
    ]
    return re.findall(r'<a href="\?tab=(\w+)#tabs"( aria-current="page")?>', nav)


@pytest.mark.parametrize("tab", TABS)
def test_each_tab_value_marks_that_tab_current_and_nothing_else(client, tab):
    found = current_tabs(page(client, resource(), tab=tab))
    assert [name for name, _ in found] == list(TABS)  # four real links, in order
    assert [name for name, is_current in found if is_current] == [tab]


@pytest.mark.parametrize(
    "junk", ["nonsense", "", "HOURS", "../x", "hours%20"]
)  # a NUL is a 400 now (test_edge_cases)
def test_an_unknown_tab_falls_back_to_overview(client, junk):
    res = resource(description="About the lounge")
    html = page(client, res, tab=junk)
    assert [n for n, c in current_tabs(html) if c] == ["overview"]
    assert "About the lounge" in main(html)


def test_the_overview_tab_shows_description_category_and_where(client):
    food = Category.objects.create(name="Food", icon_key="tools-kitchen-2", rank_tier=2)
    bld = building(name="Atkins")
    res = resource(building=bld, floor="2", description="Snacks and coffee.")
    res.categories.add(food)
    html = main(page(client, res))
    panel = html[html.index('class="cc-tabpanel"') :]
    assert "Snacks and coffee." in panel
    assert re.search(r"<dt>Category</dt>\s*<dd>Food</dd>", panel)
    assert f'<a href="/buildings/{bld.pk}/">Atkins</a>, floor 2' in panel
    assert "Always open" not in panel  # hours live on their own tab


def test_the_overview_tab_with_nothing_filled_in_says_so(client):
    html = main(page(client, resource()))
    assert "No description yet." in html and "Uncategorised" in html
    assert "Not inside a building" in html


def test_the_hours_tab_shows_hours_text_and_the_unknown_access_wording(client):
    bld = building(access_schedule_status=Building.AccessScheduleStatus.NOT_PUBLISHED)
    res = resource(building=bld, hours="Mon-Fri 8 AM to 5 PM")
    html = main(page(client, res, tab="hours"))
    assert "Mon-Fri 8 AM to 5 PM" in html
    assert "<dt>Access</dt>" in html and "Access schedule not published" in html
    assert "cc-pill--rest" not in html[html.index('class="cc-tabpanel"') :]  # nothing invented


def test_the_hours_tab_uses_the_models_own_unknown_wording_not_new_text(client):
    res = resource(building=building())  # access_schedule_status defaults to unknown
    html = main(page(client, res, tab="hours"))
    assert re.search(r"<dt>Access</dt>\s*<dd>\s*Unknown\s*</dd>", html)


def test_the_hours_tab_without_hours_or_a_building_says_not_listed(client):
    html = main(page(client, resource(), tab="hours"))
    assert "Not listed" in html and "<dt>Access</dt>" not in html


def test_the_hours_tab_shows_published_access_with_its_windows(client):
    bld = building()
    all_day_windows(bld)
    html = main(page(client, resource(building=bld), tab="hours"))
    panel = html[html.index('class="cc-tabpanel"') :]
    assert "Open to all" in panel and "cc-pill--rest" in panel
    assert re.search(r"Open to all, 12:00 AM to 11:59 PM", panel)
    assert "not when a service is staffed" in panel


def test_the_events_tab_lists_upcoming_events_with_links(client):
    res = resource()
    soon = event(res, timedelta(hours=3), title="Study night")
    later = event(res, timedelta(days=9), title="Open house")
    html = main(page(client, res, tab="events"))
    panel = html[html.index('class="cc-tabpanel"') :]
    assert f'href="{reverse("event_detail", args=[soon.pk])}">Study night</a>' in panel
    assert f'href="{reverse("event_detail", args=[later.pk])}">Open house</a>' in panel
    assert panel.index("Study night") < panel.index("Open house")  # soonest first
    assert "No upcoming events here." not in panel


def test_the_events_tab_with_no_events_shows_the_empty_state(client):
    html = main(page(client, resource(), tab="events"))
    assert "No upcoming events here." in html and f'href="{reverse("events")}"' in html


def test_the_events_tab_label_carries_the_count_only_when_there_are_events(client):
    res = resource()
    assert '<span class="cc-subtab-long">Events here</span>' in page(client, res)
    assert "cc-pill--mute" not in current_tabs_nav(page(client, res))
    event(res, timedelta(hours=2))
    event(res, timedelta(hours=4))
    nav = current_tabs_nav(page(client, res))
    assert re.search(r'Events</span> <span class="cc-pill cc-pill--mute">2</span></a>', nav)


def test_events_here_respects_who_may_see_them(client):
    res = resource()
    hidden_club = Club.objects.create(name="Pending Club", status=Club.Status.PENDING)
    event(res, club=hidden_club, title="Secret meeting")
    assert "Secret meeting" not in main(page(client, res, tab="events"))


def test_the_reports_tab_has_the_existing_report_link(client):
    res = resource()
    html = main(page(client, res, tab="reports"))
    panel = html[html.index('class="cc-tabpanel"') :]
    assert f'href="/reports/new/?target_type=resource&amp;target_id={res.pk}"' in panel
    assert "Report a problem" in panel


# --- header and side column ---------------------------------------------------------------------


def test_the_header_has_name_pills_save_directions_and_report(client):
    rest = Category.objects.create(name="Rest", icon_key="armchair", rank_tier=1)
    bld = building(name="Woodward")
    all_day_windows(bld)
    res = resource("2nd floor lounge", building=bld, floor="2")
    res.categories.add(rest)
    html = main(page(client, res))
    head = html[html.index('<header class="cc-resource-head"') : html.index("</header>")]
    assert "<h1>2nd floor lounge</h1>" in head
    assert "Woodward, floor 2" in head
    assert '<span class="cc-pill cc-pill--rest">Rest</span>' in head  # the type pill
    assert '<span class="cc-pill cc-pill--rest">Open to all</span>' in head  # the live status pill
    assert "cc-ico--rest" in head and "<svg" in head
    assert "Save" in head and "maps.apple.com" in head and "google.com/maps" in head
    assert f"target_id={res.pk}" in head and ">Report</a>" in head.replace("</svg>", "")


def test_the_status_pill_is_hidden_when_access_is_unknown(client):
    res = resource(building=building())
    head = main(page(client, res))
    head = head[head.index('<header class="cc-resource-head"') : head.index("</header>")]
    assert "Open to all" not in head and "Restricted" not in head and "49er" not in head
    assert 'class="cc-pills"' not in head  # no pill at all, not even an empty one
    assert "None" not in head


def test_the_breadcrumb_links_explore_and_the_building(client):
    bld = building(name="Atkins")
    html = main(page(client, resource("Quiet room", building=bld)))
    crumbs = html[html.index('<nav class="cc-crumbs"') : html.index("</nav>")]
    assert f'<a href="{reverse("map")}">Resources</a>' in crumbs
    assert f'<a href="/buildings/{bld.pk}/">Atkins</a>' in crumbs
    assert crumbs.rstrip().endswith("Quiet room</li>\n    </ol>") or "Quiet room</li>" in crumbs


def test_a_resource_with_no_building_has_no_building_crumb_or_access(client):
    html = main(page(client, resource("Bench"), tab="hours"))
    assert "Not inside a building" in html and "<dt>Access</dt>" not in html
    assert "/buildings/" not in html


def test_the_side_column_has_a_hidden_until_ready_map_and_the_directions_links(client):
    res = resource()
    html = main(page(client, res))
    aside = html[html.index('<aside class="cc-resource-aside"') :]
    assert re.search(
        r'<div class="cc-mini-map" data-resource-map data-lat="35\.3061\d*" '
        r'data-lng="-80\.7322\d*" hidden></div>',
        aside,
    )
    assert "maps.apple.com" in aside and "google.com/maps" in aside
    assert "Something wrong?" in aside


def test_the_hours_today_card_is_hidden_when_there_is_nothing_to_show(client):
    assert "Hours today" not in page(client, resource())
    assert "Hours today" not in page(client, resource("Other", building=building()))


def test_the_hours_today_card_shows_hours_text_and_door_access(client):
    bld = building()
    all_day_windows(bld)
    html = page(client, resource(building=bld, hours="Open late"))
    card = html[html.index("Hours today") :][:700]
    assert "Open late" in card and "Open to all" in card
    assert "Door access, which can differ" in card


def test_happening_here_this_week_lists_only_events_within_seven_days(client):
    res = resource()
    event(res, timedelta(hours=5), title="Tonight")
    event(res, timedelta(days=1), title="Tomorrow")
    event(res, timedelta(days=3), title="Midweek")
    event(res, timedelta(days=5), title="Later this week")
    event(res, timedelta(days=10), title="Next month")
    html = main(page(client, res))
    card = html[html.index("Happening here this week") : html.index("Something wrong?")]
    assert all(title in card for title in ("Tonight", "Tomorrow", "Midweek"))
    assert "Next month" not in card  # outside the week
    assert "Later this week" not in card  # inside the week, but the card is a short list
    assert card.count('class="cc-event-row"') == 3


def test_an_event_beyond_a_week_never_shows_in_the_side_card(client):
    res = resource()
    event(res, timedelta(days=10), title="Next month")
    html = main(page(client, res))
    assert "Happening here this week" not in html
    assert "Next month" in main(page(client, res, tab="events"))  # still on its own tab


def test_happening_here_is_hidden_without_events(client):
    assert "Happening here this week" not in page(client, resource())


# --- rules from the code, not the board ------------------------------------------------------------


def test_the_buildings_admin_only_contact_is_never_on_the_page(client):
    bld = building(
        contact_name="Pat Facilities",
        contact_email="desk@example.edu",
        contact_phone="704-555-0199",
    )
    res = resource(building=bld)
    client.force_login(author())
    for tab in TABS:
        html = page(client, res, tab=tab)
        for secret in ("Pat Facilities", "desk@example.edu", "704-555-0199"):
            assert secret not in html, (tab, secret)


def test_typical_open_close_times_are_never_printed_even_in_door_access(client):
    hours = {"typical_open_time": time(7, 17), "typical_close_time": time(22, 43)}
    bld = building(**hours)
    res = resource(building=bld, **hours)
    for tab in TABS:
        html = page(client, res, tab=tab)
        for fragment in ("7:17", "07:17", "22:43", "10:43"):
            assert fragment not in html, (tab, fragment)


# --- signed in or out, cost, the building page ------------------------------------------------------


def test_the_page_renders_for_signed_out_visitors_on_every_tab(client):
    res = resource(building=building(), description="d")
    for tab in TABS:
        assert client.get(url(res, tab=tab)).status_code == 200


def test_the_page_renders_for_a_signed_in_student_with_a_saved_place(client):
    res = resource()
    client.force_login(author())
    assert client.get(url(res)).status_code == 200


def test_the_query_count_does_not_grow_with_tips_or_events(client):
    res = resource(building=building())
    all_day_windows(res.building)
    club = Club.objects.create(name="Chess", status=Club.Status.APPROVED)

    def queries():
        with CaptureQueriesContext(connection) as captured:
            assert client.get(url(res)).status_code == 200
        return len(captured)

    tip(res, "availability", availability_signal="full")
    event(res, timedelta(hours=1), club=club)
    small = queries()
    for i in range(12):
        tip(res, text=f"Tip {i}")
        event(res, timedelta(hours=i + 2), club=club)
    assert queries() == small


def test_the_building_page_has_the_tips_card_and_tabs_like_the_resource_page(client):
    bld = building(name="Atkins")
    tip_text = "Elevator out"
    Tip.objects.create(user=author(), building=bld, tip_type="issue", text=tip_text)
    client.force_login(author())
    html = main(client.get(reverse("building_detail", args=[bld.pk])).content.decode())
    # Phase 20a: the building page adopted the resource page's tips card, tabs and side column.
    assert "Active tips" in html and tip_text in html and "Add a tip" in html
    assert "cc-tipcard" in html and "cc-subtabs" in html
    assert 'aria-label="1 active tips"' in html  # the count pill
    assert "expires" not in html or "expires in" in html  # shared list still renders


# --- CSS and JS contract ------------------------------------------------------------------------------


def rule(selector):
    start = SITE.index("\n" + selector + " {")
    open_at = SITE.index("{", start)
    return SITE[open_at + 1 : SITE.index("}", open_at)]


def test_two_columns_on_wide_screens_and_stacked_on_phones():
    assert "grid-template-columns: minmax(0, 1fr);" in rule(".cc-resource-grid")
    wide = SITE[SITE.index("@media (min-width: 900px) {\n  .cc-resource-grid") :]
    assert "grid-template-columns: minmax(0, 1fr) 21rem;" in wide[: wide.index("}\n}") + 3]


def test_the_page_can_shrink_to_a_phone_without_sideways_scroll():
    assert "min-width: 0;" in rule(".cc-page.cc-resource")
    assert "overflow-x: auto;" in rule(".cc-subtabs")


def test_taps_are_at_least_44px_on_the_interactive_parts():
    for selector in (
        ".cc-subtabs a",
        ".cc-crumbs a",
        ".cc-tipcard .cc-chip",
    ):
        assert "min-height: 2.75rem;" in rule(selector), selector
    assert "min-height: 2.75rem;" in rule(".cc-add-tip summary")
    # The vote pill (Phase 20g) is about 30px with a mouse and 44px on touch.
    assert "min-height: 1.9rem;" in rule(".cc-vote-btn")
    coarse = SITE[SITE.index("@media (pointer: coarse) {\n  .cc-vote-btn") :]
    assert "min-height: 2.75rem;" in coarse[: coarse.index("}\n}") + 3]


def test_the_phone_tabs_use_the_short_hours_label():
    assert "display: none;" in rule(".cc-subtab-short")
    phone = SITE[SITE.index("@media (max-width: 759px) {\n  /* The board's phone version") :]
    assert "display: none;" in phone[phone.index(".cc-subtab-long") :][:80]


def test_the_mini_map_script_stays_hidden_unless_the_map_is_really_there():
    assert 'typeof L === "undefined"' in MAP_JS  # Leaflet failed to load: stay hidden
    assert "box.hidden = false;" in MAP_JS
    assert MAP_JS.index('typeof L === "undefined"') < MAP_JS.index("box.hidden = false;")
    for option in (
        "zoomControl: false",
        "dragging: false",
        "scrollWheelZoom: false",
        "keyboard: false",
    ):
        assert option in MAP_JS
    assert "https://tile.openstreetmap.org/{z}/{x}/{y}.png" in MAP_JS  # same tiles as Explore


def test_the_page_loads_leaflet_and_the_mini_map_script_deferred(client):
    head = page(client, resource())
    head = head[: head.index("</head>")]
    assert "unpkg.com/leaflet@1.9.4/dist/leaflet.css" in head
    assert re.search(r'<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js" defer>', head)
    assert re.search(r'<script src="[^"]*resource_map\.js" defer>', head)
    assert head.index("leaflet.js") < head.index("resource_map.js")  # deferred scripts run in order


def test_the_mini_map_attribution_beats_leaflets_own_white_background():
    # leaflet.css loads after site.css; an equally specific rule would lose and leave
    # a white box on the dark map (found in a real browser).
    body = rule(".cc-mini-map.leaflet-container .leaflet-control-attribution")
    assert "background: var(--surface);" in body and "color: var(--ink-2);" in body


def test_the_short_tab_labels_are_never_aria_hidden():
    # On a phone the long label is display:none, so an aria-hidden short label left the
    # Hours and Events tabs with no accessible name at all (found while checking overflow).
    html = (ROOT / "resources" / "templates" / "resources" / "resource_detail.html").read_text(
        "utf-8"
    )
    shorts = re.findall(r'<span class="cc-subtab-short"[^>]*>', html)
    assert len(shorts) == 2 and all("aria-hidden" not in tag for tag in shorts)


@pytest.mark.parametrize("tab", TABS)
def test_every_tab_link_has_visible_text_in_both_label_sets(client, tab):
    nav = current_tabs_nav(page(client, resource(), tab=tab))
    for link in re.findall(r"<a href=\"\?tab=\w+#tabs\"[^>]*>(.*?)</a>", nav, re.S):
        text = re.sub(r"<[^>]+>", "", link).strip()
        assert text, link
        # a long label and a short label, or one plain label: never only an aria-hidden one
        assert "aria-hidden" not in link

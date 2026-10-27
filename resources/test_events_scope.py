"""The Events page's My clubs | All clubs switch, place search and "+N more"
(docs/redesign/Events-For-You.dc.html, Events-Clubs-Filter.dc.html)."""

import re
from datetime import datetime, timedelta
from itertools import count
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from resources.clubs import seed_default_roles
from resources.models import (
    Building,
    Club,
    ClubMembership,
    Event,
    EventRegistration,
    Resource,
)

pytestmark = pytest.mark.django_db
User = get_user_model()
_counter = count(1)
CSS = Path(settings.BASE_DIR) / "static" / "css"


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def mid_month(day=15, hour=12):
    today = timezone.localdate()
    return timezone.make_aware(datetime(today.year, today.month, day, hour))


def make_club(name):
    club = Club.objects.create(name=name, status=Club.Status.APPROVED)
    seed_default_roles(club)
    return club


def join(user, club):
    ClubMembership.objects.create(
        user=user, club=club, role=club.roles.get(rank=5), status=ClubMembership.Status.ACTIVE
    )


def make_event(club, title, day=15, hour=12, **fields):
    start = mid_month(day, hour)
    return Event.objects.create(
        club=club, title=title, start_time=start, end_time=start + timedelta(hours=1), **fields
    )


def session(host, title, day=16, **fields):
    start = mid_month(day, 10)
    return Event.objects.create(
        title=title,
        start_time=start,
        end_time=start + timedelta(hours=1),
        created_by=host,
        **fields,
    )


def get(client, **params):
    # The events sit mid-month, which may already be in the past: ask for past ones too, so the
    # tests do not depend on today's date.
    params.setdefault("past", "1")
    return client.get(reverse("events"), params)


def all_text(response):
    return response.content.decode()


@pytest.fixture
def world():
    me = User.objects.create_user("me", first_name="Me", last_name="Self")
    other = User.objects.create_user("other")
    mine, theirs, third = make_club("Robotics"), make_club("Chess"), make_club("Film")
    join(me, mine)
    make_event(mine, "Robotics night")
    make_event(theirs, "Chess night")
    make_event(third, "Film night")
    return {"me": me, "other": other, "mine": mine, "theirs": theirs, "third": third}


def event_titles(response):
    html = response.content.decode()
    return set(re.findall(r'class="cc-evlink" href="/events/\d+/">([^<]+)</a>', html))


def listed(client, **params):
    return event_titles(get(client, view="list", **params))


# --- which events each mode shows --------------------------------------------------------------


def test_a_visitor_sees_all_clubs_and_is_offered_sign_in_for_my_clubs(client, world):
    response = get(client, view="list")
    html = all_text(response)
    assert listed(client) >= {"Robotics night", "Chess night", "Film night"}
    assert response.context["scope"]["mode"] == "all"
    assert 'aria-current="true">All clubs' in html
    assert "Sign in</a> to see just your clubs" in html
    assert 'href="/accounts/login/?next=' in html


def test_a_visitor_asking_for_my_clubs_still_gets_all_clubs(client, world):
    assert get(client, clubs="mine").context["scope"]["mode"] == "all"


def test_a_signed_in_member_opens_on_my_clubs(client, world):
    client.force_login(world["me"])
    response = get(client, view="list")
    assert response.context["scope"]["mode"] == "mine"
    assert listed(client) == {"Robotics night"}
    html = all_text(response)
    assert re.search(r'aria-current="true"><svg.*?</svg>My clubs', html, re.S)
    assert "Showing your clubs and sessions you joined." in html


def test_my_clubs_also_has_events_you_registered_for_and_sessions_you_joined_or_host(client, world):
    me = world["me"]
    registered = make_event(world["theirs"], "Chess tournament", day=20)
    EventRegistration.objects.create(user=me, event=registered, status="registered")
    waitlisted = make_event(world["third"], "Film marathon", day=21)
    EventRegistration.objects.create(user=me, event=waitlisted, status="waitlisted")
    cancelled_reg = make_event(world["third"], "Film dropped", day=22)
    EventRegistration.objects.create(user=me, event=cancelled_reg, status="cancelled")
    session(me, "My study session")
    joined = session(world["other"], "Their study session", day=17)
    EventRegistration.objects.create(user=me, event=joined, status="registered")
    session(world["other"], "Unrelated session", day=18)
    client.force_login(me)
    assert listed(client) == {
        "Robotics night",
        "Chess tournament",
        "Film marathon",
        "My study session",
        "Their study session",
    }


def test_an_event_that_matches_two_ways_is_listed_once(client, world):
    event = Event.objects.get(title="Robotics night")
    EventRegistration.objects.create(user=world["me"], event=event, status="registered")
    client.force_login(world["me"])
    response = get(client, view="list")
    assert response.content.decode().count('class="cc-evlink" href="/events/') == 1
    assert response.context["event_total"] == 1


def test_my_clubs_still_respects_who_may_see_an_event(client, world):
    make_event(world["mine"], "Officers only", day=19, members_only=True)
    client.force_login(world["other"])  # not a member of Robotics
    join(world["other"], world["theirs"])
    assert "Officers only" not in listed(client)
    client.force_login(world["me"])
    assert "Officers only" in listed(client)


def test_all_clubs_is_everything_even_for_a_member(client, world):
    client.force_login(world["me"])
    response = get(client, view="list", clubs="all")
    assert response.context["scope"]["mode"] == "all"
    assert event_titles(response) >= {"Robotics night", "Chess night", "Film night"}


def test_clubs_mine_chooses_my_clubs_on_purpose(client, world):
    client.force_login(world["me"])
    assert listed(client, clubs="mine") == {"Robotics night"}


# --- the default for someone with nothing -------------------------------------------------------


def test_with_no_club_and_nothing_registered_it_opens_on_all_clubs_with_a_hint(client, world):
    client.force_login(world["other"])
    response = get(client, view="list")
    assert response.context["scope"]["mode"] == "all"
    assert response.context["scope"]["hint"] is True
    html = all_text(response)
    assert "have not registered for anything yet, so this shows every club" in html
    assert {"Robotics night", "Chess night"} <= event_titles(response)


def test_one_registration_is_enough_to_open_on_my_clubs(client, world):
    event = Event.objects.get(title="Chess night")
    EventRegistration.objects.create(user=world["other"], event=event, status="registered")
    client.force_login(world["other"])
    response = get(client, view="list")
    assert response.context["scope"]["mode"] == "mine" and not response.context["scope"]["hint"]
    assert event_titles(response) == {"Chess night"}


def test_hosting_a_session_is_enough_too(client, world):
    session(world["other"], "I host this")
    client.force_login(world["other"])
    assert get(client).context["scope"]["mode"] == "mine"


def test_an_explicit_choice_never_shows_the_hint(client, world):
    client.force_login(world["other"])
    response = get(client, clubs="all")
    assert response.context["scope"]["hint"] is False
    assert "so this shows every club" not in all_text(response)


# --- picking clubs and sharing the address -------------------------------------------------------


def test_picked_clubs_are_all_clubs_narrowed_and_the_banner_names_them(client, world):
    client.force_login(world["me"])  # even a member whose default is My clubs
    a, b = world["theirs"].pk, world["third"].pk
    response = get(client, view="list", club=[a, b])
    assert response.context["scope"]["mode"] == "all"
    assert event_titles(response) == {"Chess night", "Film night"}
    html = all_text(response)
    assert "All clubs: showing Chess and Film only." in html
    assert "Back to My clubs" in html
    assert html.count("cc-chip--removable") == 2


def test_one_picked_club_reads_naturally(client, world):
    response = get(client, club=world["theirs"].pk)
    assert "All clubs: showing Chess only." in all_text(response)


def test_the_two_shareable_forms_work_for_a_visitor(client, world):
    assert event_titles(get(client, view="list", clubs="all")) >= {"Robotics night"}
    picked = get(client, view="list", club=[world["mine"].pk, world["theirs"].pk])
    assert event_titles(picked) == {"Robotics night", "Chess night"}


def test_segment_links_keep_the_other_filters_and_drop_the_club_choice(client, world):
    client.force_login(world["me"])
    response = get(client, type="social", q="night", club=world["theirs"].pk, clubs="all", page=3)
    scope = response.context["scope"]
    for url in (scope["mine_url"], scope["all_url"]):
        assert "type=social" in url and "q=night" in url
        assert "club=" not in url.replace("clubs=", "") and "page=" not in url
    assert scope["mine_url"].endswith("clubs=mine") and scope["all_url"].endswith("clubs=all")


def test_my_club_rows_link_to_that_club_only_keeping_other_filters(client, world):
    client.force_login(world["me"])
    response = get(client, type="social")
    rows = response.context["club_filter"]["mine"]
    assert len(rows) == 1
    assert rows[0]["pick_url"] == f"/events/?type=social&past=1&club={world['mine'].pk}"
    html = all_text(response)
    assert (
        'class="cc-myclubs-row"' in html
        and "Events from your clubs, plus events you registered" in html
    )


def test_a_member_with_no_club_in_my_clubs_mode_is_told_where_to_go(client, world):
    event = Event.objects.get(title="Chess night")
    EventRegistration.objects.create(user=world["other"], event=event, status="registered")
    client.force_login(world["other"])
    assert "You are not in a club yet." in all_text(get(client))


def test_the_switch_shows_how_many_clubs_each_side_has(client, world):
    client.force_login(world["me"])
    scope = get(client).context["scope"]
    assert (scope["mine_count"], scope["all_count"]) == (1, 3)
    html = all_text(get(client))
    assert re.search(r"My clubs <span class=\"cc-seg-n\">1</span>", html)
    assert re.search(r"All clubs <span class=\"cc-seg-n\">3</span>", html)
    Club.objects.create(name="Pending one", status=Club.Status.PENDING)
    assert get(client).context["scope"]["all_count"] == 3  # only approved clubs count


def test_the_rail_form_keeps_an_explicit_choice(client, world):
    client.force_login(world["me"])
    assert 'name="clubs" value="all"' in all_text(get(client, clubs="all"))
    assert 'name="clubs"' not in all_text(get(client))


# --- search, past, the month ----------------------------------------------------------------------


def test_search_finds_events_by_place_too(client, world):
    building = Building.objects.create(
        name="Woodward Hall",
        campus_number="7",
        latitude="35.3",
        longitude="-80.7",
        building_type="academic",
    )
    room = Resource.objects.create(
        name="Reading Room Alpha", latitude="35.3", longitude="-80.7", building=building
    )
    make_event(world["theirs"], "At the hall", day=10, building=building)
    make_event(world["theirs"], "In the room", day=11, resource=room)
    make_event(world["theirs"], "Detail only", day=12, location_detail="Cone 210 lounge")
    make_event(world["theirs"], "Nowhere", day=13)
    assert listed(client, q="woodward") == {"At the hall"}
    assert listed(client, q="alpha") == {"In the room"}
    assert listed(client, q="cone 210") == {"Detail only"}
    assert "Nowhere" in listed(client, q="nowhere")  # the title still matches
    assert 'placeholder="Search title, club or place"' in all_text(get(client))


def test_the_rail_toggle_is_called_show_past_events(client, world):
    html = all_text(get(client))
    assert "Show past events" in html and "Include past events" not in html


def test_a_day_with_more_than_two_events_shows_two_and_plus_n_more(client, world):
    club = world["theirs"]
    for hour in (9, 11, 13, 15):
        make_event(club, f"Busy {hour}", day=14, hour=hour)
    html = all_text(get(client, view="month"))
    assert len(re.findall(r">Busy \d+</span>", html)) == 2
    assert "+2 more" in html
    for hour in (9, 11, 13):
        make_event(club, f"Three {hour}", day=20, hour=hour)
    html = all_text(get(client, view="month"))
    assert len(re.findall(r">Three \d+</span>", html)) == 2 and "+1 more" in html
    make_event(club, "Calm one", day=8)
    make_event(club, "Calm two", day=8, hour=14)
    assert "Calm two" in all_text(get(client, view="month")) and "Calm one" in all_text(
        get(client, view="month")
    )


def test_the_banner_counts_this_months_events_in_the_month_view(client, world):
    client.force_login(world["me"])
    html = all_text(get(client, view="month"))
    assert "1 event</strong> this month" in html


# --- the layout contract ---------------------------------------------------------------------------


def test_the_rail_is_310px_and_the_page_is_wide():
    css = (CSS / "events-scope.css").read_text("utf-8")
    assert "19.375rem minmax(0, 1fr)" in css  # 310px
    assert "max-width: var(--page-max)" in css  # 90rem, set once in site.css


def test_the_events_page_loads_its_own_styles(client, world):
    html = all_text(get(client))
    assert "css/events-scope.css" in html and "css/clubs-home.css" in html


# --- cost ---------------------------------------------------------------------------------------------


def count_queries(client, **params):
    with CaptureQueriesContext(connection) as captured:
        assert client.get(reverse("events"), {"past": "1", **params}).status_code == 200
    return len(captured)


@pytest.mark.parametrize("clubs", ["mine", "all"])
def test_the_query_count_does_not_grow_with_events_or_clubs(client, world, clubs):
    client.force_login(world["me"])
    small = count_queries(client, clubs=clubs)
    for number in range(15):
        club = make_club(f"Extra {number}")
        join(world["me"], club)
        for day in range(3):
            make_event(club, f"Extra {number}-{day}", day=day + 1)
    assert count_queries(client, clubs=clubs) == small


# --- the board's rail and header (Events-For-You.dc.html) -------------------------------------------


def test_the_rail_runs_search_type_clubs_then_the_rules_note(client, world):
    client.force_login(world["me"])
    html = all_text(get(client, view="month"))
    rail_html = html[html.index('id="events-filters"') :]
    order = [
        rail_html.index(marker)
        for marker in ("events-q", 'id="events-type-label"', "events-scope-label", "cc-rules-note")
    ]
    assert order == sorted(order)
    note = rail_html[rail_html.index("cc-rules-note") :]
    for rule in (
        "Signed-in students open on My clubs.",
        "No clubs and nothing registered? It opens on All clubs with a hint.",
        (
            "Visitors who aren&#x27;t signed in see All clubs."
            if "&#x27;" in note
            else "Visitors who aren't signed in see All clubs."
        ),
        "?clubs=all",
    ):
        assert rule in note


def test_the_view_switch_sits_in_the_header_and_the_banner_on_the_month_row(client, world):
    client.force_login(world["me"])
    html = all_text(get(client, view="month"))
    header = html[html.index('<header class="cc-events-head">') : html.index("</header>")]
    assert "cc-view-switch" in header and "Post event" in header and "Browse clubs" not in header
    toolbar = html[html.index('<div class="cc-toolbar">') :]
    toolbar = toolbar[: toolbar.index("cc-weekstrip") if "cc-weekstrip" in toolbar else 4000]
    assert toolbar.index("cc-toolbar-nav--month") < toolbar.index("cc-scope-banner")
    assert "cc-view-switch" not in toolbar


def test_the_month_nav_is_previous_month_name_next_then_today(client, world):
    client.force_login(world["me"])
    html = all_text(get(client, view="month"))
    nav = html[html.index("cc-toolbar-nav--month") :][:2500]
    positions = [nav.index(marker) for marker in ("Previous month", "<h2>", "Next month", "Today")]
    assert positions == sorted(positions)


def test_my_clubs_carries_the_star_and_the_board_month_cell_is_136px():
    scope = (
        Path(settings.BASE_DIR) / "resources/templates/resources/_events_scope.html"
    ).read_text()
    assert (
        "m12 4 2.5 5.2 5.5.8" in scope[: scope.index("cc-seg-opt", scope.index("cc-seg-opt") + 1)]
    )
    site = (CSS / "site.css").read_text()
    cell = site[site.index(".cc-cal td {") :][:200]
    assert "height: 8.5rem" in cell

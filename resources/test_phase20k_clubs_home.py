"""Phase 18 task 7 / Phase 19b / Phase 20k: the Clubs home (resources.club_pages.club_list,
templates/resources/club_list.html and _club_tile.html, docs/redesign/Clubs-Home.dc.html): search and
interest chips, the Featured row, club cards with Join / Joined / Requested and the next event, paging
and empty states."""

import itertools
import re
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from resources.models import Building, Club, Event, EventRegistration, Resource

ROOT = Path(settings.BASE_DIR)
SITE = (ROOT / "static" / "css" / "site.css").read_text("utf-8")
URL = "/clubs/"
User = get_user_model()
_counter = itertools.count(1)
# One fixed moment, frozen for every test in this file. It used to be the time the module was
# imported, so a full run that reached these tests more than an hour after collection (a slow
# run, a laptop that slept) had events that were no longer upcoming and a different query count.
NOW = datetime(2026, 10, 20, 16, 0, 0, tzinfo=UTC)  # noon in Charlotte, mid-week

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch):
    """The view, the events and ``auto_now_add`` all read the same frozen ``timezone.now``."""
    monkeypatch.setattr(timezone, "now", lambda: NOW)


@pytest.fixture(autouse=True)
def plain_static_files(settings):
    """Render pages without needing a collected staticfiles manifest."""
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def club(name=None, category="other", status=Club.Status.APPROVED, **fields):
    return Club.objects.create(
        name=name or f"Club {next(_counter):03d}", category=category, status=status, **fields
    )


def event(club_, start_in=timedelta(days=1), **fields):
    start = timezone.now() + start_in
    return Event.objects.create(
        club=club_,
        title=fields.pop("title", f"Event {next(_counter)}"),
        start_time=start,
        end_time=start + timedelta(hours=2),
        **fields,
    )


def page(client, **params):
    return client.get(URL, params).content.decode()


def section(html, marker):
    start = html.index(marker)
    return html[start : html.index("</section>", start)]


def card_names(html):
    grid = section(html, 'id="all-clubs"')
    return re.findall(r'class="cc-ctile-link"[^>]*>([^<]+)</a>', grid)


# --- the page ------------------------------------------------------------------------


def test_the_home_has_the_title_a_get_search_with_a_label_and_the_register_link(client):
    html = page(client)
    assert "<h1>Clubs</h1>" in html and "0 clubs · find one and ask to join" in html
    form = html[html.index('<form method="get"') : html.index("</form>")]
    assert 'role="search"' in form and 'name="q"' in form
    assert 'for="club-search"' in form and 'id="club-search"' in form  # a real label
    assert "/clubs/register/" in html


def test_the_url_name_and_path_are_unchanged():
    assert reverse("club_list") == URL


# --- the grid: cards, filters, search, paging ---------------------------------------------------


def tile(html, name, *, scope='id="all-clubs"'):
    """The first card in the ``scope`` section (All clubs unless told otherwise) whose club name
    starts with ``name``. The Featured row is built from different data, so tests ask for it by name.
    """
    html = section(html, scope)
    for block in re.findall(r'<li class="cc-ctile">.*?</li>', html, flags=re.S):
        if re.search(rf'class="cc-ctile-link"[^>]*>{re.escape(name)}', block):
            return block
    raise AssertionError(f"no card for {name!r}")


def test_a_card_shows_initials_name_category_members_and_the_next_event(client):
    club("Debate & Discourse Society", category="academic")
    event(Club.objects.get(name__startswith="Debate"), timedelta(days=3), title="Practice")
    card = tile(page(client), "Debate")
    assert ">DD<" in card and "Debate &amp; Discourse Society" in card
    assert "Academic · 0 members" in card
    assert re.search(r"Next: \w{3} \d{1,2}( |:\d{2} )[AP]M", card)
    assert 'title="Practice"' in card  # the event's name stays one hover away


def test_a_card_shows_the_description_and_says_so_when_it_has_no_event(client):
    club("Bare Club", description="Casual and ladder play for every level.")
    card = tile(page(client), "Bare Club")
    assert "No upcoming events" in card and "Casual and ladder play for every level." in card
    assert "cc-ctile-about" in card


def test_the_next_event_is_public_active_and_not_over(client):
    c = club("Picky Club")
    event(c, timedelta(days=1), title="Members night", members_only=True)
    event(c, timedelta(days=2), title="Called off", status=Event.Status.CANCELLED)
    event(c, timedelta(hours=-6), title="Already over")
    event(c, timedelta(days=5), title="Open mic")
    event(c, timedelta(days=4), title="Earlier open")
    card = tile(page(client), "Picky Club")
    assert "Earlier open" in card
    for hidden in ("Members night", "Called off", "Already over", "Open mic"):
        assert hidden not in card


def test_initials_come_from_the_first_two_words():
    from resources.club_pages import club_initials

    assert club_initials("Debate & Discourse Society") == "DD"
    assert club_initials("Chess") == "C"
    assert club_initials("  quantum snacks reading group") == "QS"
    assert club_initials("!!!") == "!"


# --- Join, Joined, Requested ----------------------------------------------------------------


def test_signed_out_visitors_get_a_sign_in_link_not_a_form(client):
    c = club("Open Club")
    card = tile(page(client), "Open Club")
    assert f'href="/accounts/login/?next=/clubs/{c.pk}/"' in card and "<form" not in card


def test_each_standing_gets_its_own_button(client):
    from resources.models import ClubMembership

    me = User.objects.create_user(username="me")
    clubs = {name: club(name) for name in ("Fresh", "Member", "Pending", "Left")}
    for name, status in (("Member", "active"), ("Pending", "requested"), ("Left", "removed")):
        ClubMembership.objects.create(user=me, club=clubs[name], status=status)
    client.force_login(me)
    html = page(client)
    join = 'action="/clubs/{}/join/"'
    assert join.format(clubs["Fresh"].pk) in tile(html, "Fresh")
    assert join.format(clubs["Left"].pk) in tile(html, "Left")  # a removed member can ask again
    assert "Joined</a>" in tile(html, "Member") and "<form" not in tile(html, "Member")
    assert "Requested</a>" in tile(html, "Pending") and "<form" not in tile(html, "Pending")


def test_joining_from_a_card_posts_to_the_existing_join_view(client):
    from resources.models import ClubMembership

    c = club("Joinable")
    me = User.objects.create_user(username="me")
    client.force_login(me)
    assert client.post(f"/clubs/{c.pk}/join/").status_code == 302
    assert ClubMembership.objects.get(user=me, club=c).status == "requested"
    assert "Requested</a>" in tile(page(client), "Joinable")


# --- sorted by next event ---------------------------------------------------------------------


def test_clubs_with_an_event_come_first_soonest_first_then_the_rest_by_name(client):
    event(club("Later"), timedelta(days=9))
    event(club("Soon"), timedelta(days=1))
    event(
        club(
            "Only members",
        ),
        timedelta(days=1),
        members_only=True,
    )
    club("Aardvarks")
    club("Zebras")
    event(club("Busy"), timedelta(days=3))
    event(Club.objects.get(name="Busy"), timedelta(days=4))
    event(Club.objects.get(name="Busy"), timedelta(days=5))
    assert card_names(page(client)) == [
        "Soon",
        "Busy",
        "Later",
        "Aardvarks",
        "Only members",
        "Zebras",
    ]


def test_member_counts_are_not_multiplied_by_the_events(client):
    from resources.models import ClubMembership

    c = club("Busy Club")
    for _ in range(2):
        ClubMembership.objects.create(
            user=User.objects.create_user(username=f"m{next(_counter)}"), club=c, status="active"
        )
    for day in (1, 2, 3):
        event(c, timedelta(days=day))
    assert "2 members" in tile(page(client), "Busy Club")


# --- Featured -----------------------------------------------------------------------------------


def featured(html):
    return section(html, 'aria-labelledby="featured-heading"')


def featured_titles(html):
    return re.findall(r'class="cc-fev-link"[^>]*>([^<]+)</a>', featured(html))


def test_featured_is_the_public_events_of_the_next_7_days_soonest_first(client):
    for i in range(6):
        event(club(f"Week {i}"), timedelta(days=1, hours=i), title=f"Week event {i}")
    event(club("Next month"), timedelta(days=20), title="Far event")
    event(club("Hush"), timedelta(days=1), title="Members event", members_only=True)
    event(club("Gone", status=Club.Status.PENDING), timedelta(days=1), title="Pending club event")
    event(
        club("Called off"),
        timedelta(days=1),
        title="Cancelled event",
        status=Event.Status.CANCELLED,
    )
    Event.objects.create(
        title="A study session",
        start_time=NOW + timedelta(days=1),
        end_time=NOW + timedelta(days=1, hours=1),
    )
    html = page(client)
    assert featured_titles(html)[:6] == [f"Week event {i}" for i in range(6)]
    assert "Far event" not in featured(html)  # six this week: the week after fills only to eight
    for hidden in ("Members event", "Pending club event", "Cancelled event", "A study session"):
        assert hidden not in html


def test_the_header_says_how_many_events_start_in_the_next_7_days(client):
    for i in range(3):
        event(club(f"C{i}"), timedelta(days=i + 1))
    event(club("Later"), timedelta(days=10))
    assert "3 events in the next 7 days" in featured(page(client))
    only = Event.objects.exclude(title__startswith="Zzz")
    only.filter(club__name__in=["C1", "C2"]).delete()
    assert "1 event in the next 7 days" in featured(page(client))


def test_fewer_than_eight_fills_from_the_following_7_days_up_to_eight(client):
    for i in range(3):
        event(club(f"Soon {i}"), timedelta(days=i + 1), title=f"Soon {i}")
    for i in range(10):
        event(club(f"Later {i}"), timedelta(days=8, hours=i), title=f"Later {i}")
    event(club("Much later"), timedelta(days=15), title="Too far")
    html = page(client)
    titles = featured_titles(html)
    assert titles == [f"Soon {i}" for i in range(3)] + [f"Later {i}" for i in range(5)]
    assert len(titles) == 8
    assert "3 events in the next 7 days" in html  # the header counts only the real week
    assert "The last 5 start the week after." in html
    assert "Too far" not in html


def test_eight_or_more_this_week_means_no_fill(client):
    for i in range(8):
        event(club(f"Soon {i}"), timedelta(days=1, hours=i), title=f"Soon {i}")
    event(club("Later"), timedelta(days=8), title="Later one")
    html = page(client)
    assert len(featured_titles(html)) == 8 and "Later one" not in featured(html)
    assert "start the week after" not in html


def test_at_most_twelve_from_the_next_7_days_and_the_header_counts_them_all(client):
    for i in range(15):
        event(club(f"Busy {i:02d}"), timedelta(days=1, hours=i), title=f"Busy {i:02d}")
    html = page(client)
    assert featured_titles(html) == [f"Busy {i:02d}" for i in range(12)]
    assert "15 events in the next 7 days" in html


def test_an_event_starting_exactly_7_days_from_now_is_this_week_and_one_second_later_is_not(client):
    event(club("On the line"), timedelta(days=7), title="On the line")
    event(club("Just past"), timedelta(days=7, seconds=1), title="Just past")
    html = page(client)
    assert "1 event in the next 7 days" in html
    assert featured_titles(html) == ["On the line", "Just past"]  # the second only fills


def test_an_event_that_already_started_is_not_featured(client):
    event(club("Started"), -timedelta(minutes=1), title="Started a minute ago")
    assert "Started a minute ago" not in featured(page(client))


def test_a_featured_card_names_the_date_time_place_club_and_how_many_are_going(client):
    room = Resource.objects.create(
        name="Woodward 130", latitude=Decimal("35.3"), longitude=Decimal("-80.7")
    )
    # Wednesday Oct 21 2026, 6:00 PM in Charlotte
    start = datetime(2026, 10, 21, 22, 0, tzinfo=UTC) - NOW
    robots = club("Charlotte Robotics")
    e = event(robots, start, title="Robotics build night", capacity=30, resource=room)
    for i in range(3):
        EventRegistration.objects.create(
            user=User.objects.create_user(f"goer{i}"), event=e, status="registered"
        )
    html = featured(page(client))
    assert "<span>WED</span><strong>21</strong>" in html
    assert "6:00 PM · Woodward 130" in html
    assert ">Robotics build night</a>" in html and "Charlotte Robotics</a>" in html
    assert "3 going" in html and ">CR<" in html


def test_register_depends_on_who_is_looking(client):
    full = event(club("Full club"), timedelta(days=1), title="Full one", capacity=1)
    open_ = event(club("Open club"), timedelta(days=2), title="Open one", capacity=5)
    mine = event(club("Mine club"), timedelta(days=3), title="Mine one")
    waiting = event(
        club("Wait club"), timedelta(days=4), title="Wait one", capacity=1, waitlist_cap=3
    )
    waiting_full = event(
        club("Wait full"), timedelta(days=5), title="Waitlist full", capacity=1, waitlist_cap=1
    )
    me = User.objects.create_user("me")
    other = User.objects.create_user("other")
    EventRegistration.objects.create(user=other, event=full, status="registered")
    EventRegistration.objects.create(user=other, event=waiting, status="registered")
    EventRegistration.objects.create(user=other, event=waiting_full, status="registered")
    EventRegistration.objects.create(
        user=User.objects.create_user("w2"), event=waiting_full, status="waitlisted"
    )
    EventRegistration.objects.create(user=me, event=mine, status="registered")

    html = featured(page(client))  # a visitor
    assert (
        'href="/accounts/login/?next=/clubs/" aria-label="Sign in to register for Open one"' in html
    )
    assert "Registered" not in html

    client.force_login(me)
    html = featured(page(client))
    assert f'action="/events/{open_.pk}/register/"' in html
    assert "Join waitlist" in html  # full but the waitlist has room
    assert ">Full</span>" in html  # full, waitlist full: and "Full one" has no waitlist at all
    assert "Registered</span>" in html  # mine
    assert f'action="/events/{mine.pk}/register/"' not in html


def test_a_waitlisted_viewer_sees_that_not_a_register_button(client):
    e = event(club("Q"), timedelta(days=1), title="Queue", capacity=1, waitlist_cap=2)
    EventRegistration.objects.create(
        user=User.objects.create_user("a"), event=e, status="registered"
    )
    me = User.objects.create_user("me")
    EventRegistration.objects.create(user=me, event=e, status="waitlisted")
    client.force_login(me)
    html = featured(page(client))
    assert "On the waitlist" in html and f"/events/{e.pk}/register/" not in html


def test_with_nothing_coming_up_the_row_says_so_and_a_filter_hides_it(client):
    club("Quiet")
    html = page(client)
    assert "0 events in the next 7 days" in html
    assert "No club events are coming up yet." in html
    assert "Featured this week" not in page(client, q="quiet")


def test_carousel_markup_has_a_labelled_track_hidden_arrows_and_dots_for_the_script(client):
    event(club("One"), timedelta(days=1))
    html = featured(page(client))
    assert 'aria-roledescription="carousel"' in page(client)
    assert 'data-carousel-track tabindex="0" aria-label="Featured events, scroll sideways"' in html
    assert "data-carousel-controls hidden" in html and "data-carousel-dots hidden" in html
    assert 'aria-label="Previous events"' in html and 'aria-label="Next events"' in html
    assert "autoplay" not in html.lower() and "data-autoplay" not in html


# --- the header -----------------------------------------------------------------------------------


def test_my_clubs_is_a_header_button_only_when_signed_in(client):
    club("Any")
    assert 'href="/profile/clubs/"' not in section(page(client), '<header class="cc-clubs-head">')
    client.force_login(User.objects.create_user(username="me"))
    assert 'href="/profile/clubs/">My clubs' in section(
        page(client), '<header class="cc-clubs-head">'
    )


def test_the_interest_tiles_and_the_old_club_carousel_are_gone(client):
    club("Any", category="arts")
    html = page(client)
    for gone in ("Browse by interest", "clubs.js", "cc-interest", "cc-feature"):
        assert gone not in html


def test_choosing_an_interest_shows_only_that_category_without_the_home_sections(client):
    club("Painters", category="arts")
    club("Runners", category="sports")
    event(club("Dancers", category="arts"), timedelta(days=1))
    html = page(client, category="arts")
    assert card_names(html) == ["Dancers", "Painters"]
    assert "Featured this week" not in html
    assert '<h2 id="all-clubs-heading" class="cc-clubs-label">Arts clubs</h2>' in html
    chips = re.findall(r'<a class="cc-chip" href="[^"]*"( aria-current="true")?>([^<]+)</a>', html)
    assert [label for current, label in chips if current] == ["Arts"]


def test_an_unknown_category_is_ignored_and_shows_the_home(client):
    club("Painters", category="arts")
    html = page(client, category="knitting")
    assert "Featured this week" in html and card_names(html) == ["Painters"]


def test_search_matches_name_or_description_ignoring_case(client):
    club("Robotics Club")
    club("Chess Collective", description="We love ROBOT chess variants")
    club("Hiking Society", description="Trails")
    assert card_names(page(client, q="robot")) == ["Chess Collective", "Robotics Club"]
    html = page(client, q="robot")
    assert "Featured this week" not in html and "Search results" in html


def test_search_and_interest_combine_and_the_chips_keep_the_search(client):
    club("Robotics Club", category="academic")
    club("Robot Cooking", category="social")
    html = page(client, q="robot", category="social")
    assert card_names(html) == ["Robot Cooking"]
    assert '<input type="hidden" name="category" value="social">' in html  # search stays inside
    assert 'href="/clubs/?q=robot&amp;category=academic#all-clubs"' in html  # chips keep q


def test_a_search_with_no_matches_says_so_and_offers_to_clear_filters(client):
    club("Robotics Club")
    html = page(client, q="chess")
    assert 'No clubs match "chess".' in html
    assert '<a href="/clubs/">Clear filters</a>' in html
    assert "Robotics Club" not in html


def test_the_search_text_is_escaped(client):
    html = page(client, q='"><script>alert(1)</script>')
    assert "<script>alert(1)" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def test_twelve_clubs_per_page_with_working_previous_next_links_that_keep_the_filters(client):
    for i in range(13):
        club(f"Arts {i:02d}", category="arts")
    club("Other", category="sports")
    first = page(client, category="arts")
    assert len(card_names(first)) == 12 and "Page 1 of 2" in first
    assert (
        'rel="next" href' not in first
        and 'href="/clubs/?category=arts&amp;page=2#all-clubs"' in first
    )
    second = page(client, category="arts", page=2)
    assert card_names(second) == ["Arts 12"] and "Page 2 of 2" in second
    assert 'href="/clubs/?category=arts#all-clubs" rel="prev"' in second or (
        'rel="prev"' in second and "category=arts" in second
    )
    assert "Next</a>" not in second
    assert len(card_names(page(client, category="arts", page="junk"))) == 12  # bad page: first


def test_pending_and_rejected_clubs_never_appear_anywhere(client):
    club("Hidden Pending", status=Club.Status.PENDING, description="needle")
    club("Hidden Rejected", status=Club.Status.REJECTED, description="needle")
    event(club("Hidden Pending 2", status=Club.Status.PENDING), timedelta(days=1))
    for params in ({}, {"q": "needle"}, {"q": "Hidden"}, {"category": "other"}):
        html = page(client, **params)
        assert "Hidden Pending" not in html and "Hidden Rejected" not in html, params
        assert card_names(html) == [], params


def test_member_counts_only_count_active_members(client):
    from resources.models import ClubMembership

    approved = club("Counted Club")
    for status in ("active", "active", "requested", "removed"):
        ClubMembership.objects.create(
            user=User.objects.create_user(username=f"m{next(_counter)}"),
            club=approved,
            status=status,
        )
    assert "2 members" in page(client)


# --- signed in or out -----------------------------------------------------------------------------


def test_the_sign_in_strip_shows_to_signed_out_visitors_only(client):
    club("Any Club")
    assert 'class="cc-signin-strip"' in page(client)
    client.force_login(User.objects.create_user(username="clubber"))
    assert 'class="cc-signin-strip"' not in page(client)


def test_the_whole_page_works_without_signing_in(client):
    event(club("Open Club", category="arts"), timedelta(days=1))
    response = client.get(URL)
    assert response.status_code == 200
    assert "Open Club" in response.content.decode()


# --- cost ------------------------------------------------------------------------------------------


def captured_sql(client, **params):
    with CaptureQueriesContext(connection) as captured:
        assert client.get(URL, params).status_code == 200
    return [query["sql"] for query in captured.captured_queries]


def count_queries(client, **params):
    return len(captured_sql(client, **params))


def make_place():
    building = Building.objects.create(
        name="Fretwell",
        campus_number="9",
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
        building_type="academic",
    )
    room = Resource.objects.create(
        name="A room", latitude=Decimal("35.3"), longitude=Decimal("-80.7"), building=building
    )
    return building, room


def test_the_query_count_does_not_grow_with_the_number_of_clubs_or_events(client, monkeypatch):
    # The clock is pinned and one request is thrown away first: the count under test is the page's
    # own, not whatever one-time work the first request in a process or connection does, and no
    # event can cross the edge of the 7-day window between the two measurements.
    monkeypatch.setattr(timezone, "now", lambda: datetime(2026, 10, 20, 16, 0, tzinfo=UTC))
    # Events at resources and buildings, so a missing select_related would show up as one extra
    # query per card.
    building, room = make_place()
    event(club("One", category="arts"), timedelta(hours=1), capacity=5, resource=room)
    captured_sql(client)  # warm-up, not measured
    small = captured_sql(client)
    for i in range(30):
        c = club(category=["arts", "sports", "faith"][i % 3], description="About us")
        event(c, timedelta(hours=i + 2), capacity=5, resource=room, building=building)
    grown = captured_sql(client)
    assert len(grown) == len(small), "\n".join(["small:", *small, "grown:", *grown])


@pytest.mark.parametrize("signed_in", [False, True])
def test_the_query_count_is_the_same_with_events_this_week_the_week_after_or_none(
    client, signed_in
):
    """It used to skip a query when nothing was featured, so a clock that moved an event across
    the edge of the week changed the count. Now an empty carousel costs what a full one does."""
    if signed_in:
        client.force_login(User.objects.create_user("viewer"))
    club("Quiet")
    nothing = count_queries(client)
    event(club("Later"), timedelta(days=9))  # only the fill week has an event
    after = count_queries(client)
    event(club("Soon"), timedelta(days=1))
    this_week = count_queries(client)
    for i in range(20):
        event(club(f"More {i}"), timedelta(days=1, hours=i))
    crowded = count_queries(client)
    assert nothing == after == this_week == crowded


@pytest.mark.parametrize(
    "moment",
    [
        datetime(2026, 10, 20, 16, 0, tzinfo=UTC),  # mid-week noon
        datetime(2026, 10, 21, 3, 59, 59, tzinfo=UTC),  # a second before local midnight
        datetime(2026, 10, 21, 4, 0, 0, tzinfo=UTC),  # local midnight
        datetime(2026, 10, 31, 23, 0, tzinfo=UTC),  # the night before the clocks change
        datetime(2026, 11, 1, 6, 30, tzinfo=UTC),  # an hour that happens twice
        datetime(2026, 12, 31, 23, 59, 59, tzinfo=UTC),  # the last second of the year
    ],
)
def test_the_query_count_does_not_depend_on_the_clock(client, monkeypatch, moment):
    """Events placed just inside and just outside the 7-day edge give one count at any time."""
    monkeypatch.setattr(timezone, "now", lambda: moment)
    counts = []
    for offset in (timedelta(hours=1), timedelta(days=7), timedelta(days=7, seconds=1)):
        event(club(), offset)
        counts.append(count_queries(client))
    assert len(set(counts)) == 1, counts


def test_a_filtered_page_does_not_run_the_featured_and_tile_queries(client):
    event(club("One", category="arts"), timedelta(hours=1), capacity=5)

    def queries(**params):
        with CaptureQueriesContext(connection) as captured:
            assert client.get(URL, params).status_code == 200
        return len(captured)

    home = queries()
    assert queries(category="arts") < home
    assert queries(q="one") < home


# --- CSS contract: three bugs a real browser found ----------------------------------------------


def rule(selector):
    """The declarations of the first rule in site.css whose selector is exactly ``selector``."""
    start = SITE.index("\n" + selector + " {")
    open_at = SITE.index("{", start)
    return SITE[open_at + 1 : SITE.index("}", open_at)]


def test_hidden_means_hidden_even_for_components_that_set_display():
    # .cc-seg sets display, which beats the browser's own
    # [hidden] rule; the buttons were visible (and dead) with JavaScript off.
    assert "display: none !important;" in rule("[hidden]")


def test_the_clubs_page_can_shrink_to_the_viewport_inside_main():
    assert "min-width: 0;" in rule(".cc-page.cc-clubs")


# --- the board's card and header (Clubs-Home-Announcements.dc.html) ---------------------------------


def test_the_next_event_is_the_weekday_and_hour_with_minutes_only_when_there_are_some():
    from resources.club_pages import short_when

    assert short_when(datetime(2026, 10, 22, 23, 0, tzinfo=UTC)) == "Thu 7 PM"  # 7 PM Eastern
    assert short_when(datetime(2026, 10, 22, 23, 30, tzinfo=UTC)) == "Thu 7:30 PM"


def test_joined_and_requested_are_pills_in_the_card_footer_beside_the_next_event(client):
    from resources.models import ClubMembership

    me = User.objects.create_user(username="me")
    ClubMembership.objects.create(user=me, club=club("Member"), status="active")
    ClubMembership.objects.create(user=me, club=club("Pending"), status="requested")
    client.force_login(me)
    html = page(client)
    assert re.search(r"cc-ctile-foot.*cc-pill--rest[^>]*>Joined</a>", tile(html, "Member"), re.S)
    assert re.search(
        r"cc-ctile-foot.*cc-pill--warn[^>]*>Requested</a>", tile(html, "Pending"), re.S
    )


def test_the_accepting_members_pill_keeps_the_clubs_note_on_the_card(client):
    club("Open Door", recruiting=True, recruiting_note="Apply Friday")
    club("Closed Door")
    html = page(client)
    assert "Accepting members" in tile(html, "Open Door") and "Apply Friday" in tile(
        html, "Open Door"
    )
    assert "Accepting members" not in tile(html, "Closed Door")


def test_register_a_club_comes_before_my_clubs_and_has_the_plus(client):
    client.force_login(User.objects.create_user(username="me"))
    head = section(page(client), "cc-clubs-head")
    assert head.index("Register a club") < head.index("My clubs")
    assert 'd="M12 5v14M5 12h14"' in head[: head.index("Register a club")]


def test_the_all_clubs_heading_has_no_count_badge_and_the_subtitle_carries_the_count(client):
    for number in range(3):
        club(f"Counted {number}")
    html = page(client)
    assert "3 clubs · find one and ask to join" in html
    assert "cc-pill--mute" not in section(html, 'id="all-clubs"')

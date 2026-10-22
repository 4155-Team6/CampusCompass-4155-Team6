"""Phase 18 task 7 / Phase 19b: the Clubs home (resources.club_pages.club_list,
templates/resources/club_list.html, static/clubs.js): search, the Featured this
week carousel, Browse by interest tiles, club cards, paging and empty states."""

import itertools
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

from resources.models import Building, Club, Event, EventRegistration, Resource

ROOT = Path(settings.BASE_DIR)
CLUBS_JS = (ROOT / "static" / "clubs.js").read_text("utf-8")
SITE = (ROOT / "static" / "css" / "site.css").read_text("utf-8")
URL = "/clubs/"
User = get_user_model()
_counter = itertools.count(1)
NOW = timezone.now().replace(microsecond=0)

pytestmark = pytest.mark.django_db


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
    start = NOW + start_in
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
    return re.findall(r'class="cc-club-card-link"[^>]*>([^<]+)</a>', grid)


# --- the page ------------------------------------------------------------------------


def test_the_home_has_the_title_a_get_search_with_a_label_and_the_register_link(client):
    html = page(client)
    assert "<h1>Find your people</h1>" in html
    form = html[html.index('<form method="get"') : html.index("</form>")]
    assert 'role="search"' in form and 'name="q"' in form
    assert 'for="club-search"' in form and 'id="club-search"' in form  # a real label
    assert "/clubs/register/" in html


def test_the_url_name_and_path_are_unchanged():
    assert reverse("club_list") == URL


# --- Featured this week ------------------------------------------------------------------


def test_the_carousel_is_an_accessible_scroll_snap_region_with_labelled_controls(client):
    event(club("Chess"))
    html = page(client)
    region = section(html, '<section class="cc-featured"')
    assert 'aria-roledescription="carousel"' in region
    assert 'aria-labelledby="featured-heading"' in region and 'id="featured-heading"' in region
    assert "<h2" in region and "Featured this week" in region
    assert "Clubs hosting an event in the next 7 days" in region
    track = region[region.index("<ul") : region.index(">", region.index("<ul"))]
    assert 'tabindex="0"' in track and "aria-label=" in track  # keyboard-scrollable
    buttons = re.findall(r"<button[^>]*>", region)
    assert len(buttons) == 2 and all("aria-label=" in b for b in buttons)
    assert "data-carousel-controls hidden" in region  # shown by clubs.js only if it overflows


def test_each_card_shows_the_club_its_category_the_soonest_event_the_place_and_a_link(client):
    chess = club("Chess Club", category="gaming")
    later = event(chess, timedelta(days=4), title="Tournament")
    soonest = event(chess, timedelta(days=1, hours=2), title="Casual Night")
    html = page(client)
    card = section(html, '<li class="cc-feature">')
    assert "Chess Club" in card and "Gaming" in card
    assert "Casual Night" in card and "Tournament" not in card  # the club's soonest only
    when = timezone.localtime(soonest.start_time).strftime("%a %-I:%M %p").upper()
    assert when in card
    assert f'href="{reverse("club_detail", args=[chess.pk])}"' in card
    assert "View club" in card and later.title not in html


def test_the_place_is_the_resource_or_else_the_building_and_detail(client):
    building = Building.objects.create(
        name="Fretwell",
        campus_number="9",
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
        building_type="academic",
    )
    room = Resource.objects.create(
        name="Atkins — group room", latitude=Decimal("35.3"), longitude=Decimal("-80.7")
    )
    event(club("A Club"), timedelta(hours=1), resource=room, building=building)
    event(club("B Club"), timedelta(hours=2), building=building, location_detail="Room 120")
    event(club("C Club"), timedelta(hours=3))
    html = page(client)
    cards = html.split('<li class="cc-feature">')[1:]
    assert "Atkins — group room" in cards[0] and "Fretwell" not in cards[0]
    assert "Fretwell · Room 120" in cards[1]
    assert "cc-muted" in cards[2] and "None" not in cards[2]  # no place: no empty line


@pytest.mark.parametrize(
    "capacity,registered,waitlist,expected",
    [
        (None, 0, 0, "Open to everyone"),
        (10, 3, 0, "7 spots left"),
        (10, 9, 0, "1 spot left"),
        (10, 10, 0, "Full"),
        (10, 10, 5, "Full, waitlist open"),
    ],
)
def test_spots_left_comes_from_capacity_minus_registrations(
    client, capacity, registered, waitlist, expected
):
    scheduled = event(club("Spots Club"), capacity=capacity, waitlist_cap=waitlist)
    for _ in range(registered):
        EventRegistration.objects.create(
            user=User.objects.create_user(username=f"spot{next(_counter)}"),
            event=scheduled,
            status=EventRegistration.Status.REGISTERED,
        )
    # a waitlisted or cancelled person does not take a spot
    EventRegistration.objects.create(
        user=User.objects.create_user(username=f"wait{next(_counter)}"),
        event=scheduled,
        status=EventRegistration.Status.WAITLISTED,
    )
    assert expected in section(page(client), '<li class="cc-feature">')


def test_only_approved_clubs_with_a_public_event_this_week_are_featured_soonest_first(client):
    event(club("Later Club"), timedelta(days=5))
    event(club("Sooner Club"), timedelta(days=1))
    event(club("Pending Club", status=Club.Status.PENDING), timedelta(days=1))
    event(club("Members Club"), timedelta(days=1), members_only=True)
    event(club("Far Club"), timedelta(days=9))
    event(club("Cancelled Club"), timedelta(days=1), status=Event.Status.CANCELLED)
    region = section(page(client), '<section class="cc-featured"')
    names = re.findall(r"<h3>([^<]+)</h3>", region)
    assert names == ["Sooner Club", "Later Club"]


def test_at_most_eight_cards(client):
    for i in range(11):
        event(club(), timedelta(hours=i + 1))
    region = section(page(client), '<section class="cc-featured"')
    assert region.count('<li class="cc-feature">') == 8


def test_with_no_featured_clubs_the_section_says_so_and_points_to_the_interests(client):
    club("Quiet Club", category="arts")
    html = page(client)
    region = section(html, '<section class="cc-featured"')
    assert "No clubs have an event in the next 7 days" in region
    assert "cc-carousel" not in region and "data-carousel-controls" not in region
    assert "Browse by interest" in html  # the rest of the page still works


# --- Browse by interest --------------------------------------------------------------------


def test_each_interest_tile_counts_approved_clubs_only_and_links_to_that_category(client):
    for _ in range(3):
        club(category="arts")
    club(category="sports")
    club(category="sports", status=Club.Status.PENDING)  # never counted
    club(category="faith", status=Club.Status.REJECTED)
    tiles = section(page(client), 'aria-labelledby="interests-heading"')
    found = re.findall(
        r'<a class="cc-interest" href="([^"]+)">\s*<span[^>]*>([^<]+)</span>\s*<span[^>]*>([^<]+)</span>',
        tiles,
    )
    assert found == [
        ("/clubs/?category=arts#all-clubs", "Arts", "3 clubs"),
        ("/clubs/?category=sports#all-clubs", "Sports", "1 club"),
    ]
    assert re.search(
        r'cc-interest--all" href="#all-clubs">\s*<span[^>]*>All clubs</span>\s*<span[^>]*>4 clubs',
        tiles,
    )


def test_an_interest_with_no_approved_clubs_has_no_tile(client):
    club(category="arts")
    tiles = section(page(client), 'aria-labelledby="interests-heading"')
    assert "Arts" in tiles and "Faith" not in tiles and "Gaming" not in tiles


def test_no_interest_section_when_there_are_no_clubs_at_all(client):
    html = page(client)
    assert "Browse by interest" not in html  # not even as a hint in the empty carousel
    assert "No clubs have been approved yet." in html
    assert "No clubs have an event in the next 7 days." in html


# --- the grid: cards, filters, search, paging ---------------------------------------------------


def test_a_club_card_shows_name_pill_short_description_meeting_info_and_members(client):
    long_text = "We build robots. " * 20
    club(
        "Robotics",
        category="academic",
        description=long_text,
        meeting_info="Thursdays 6 PM, Woodward 128",
    )
    html = page(client)
    card = section(html, '<li class="cc-club-card">')
    assert '<a class="cc-club-card-link"' in card and "Robotics" in card
    assert '<span class="cc-pill cc-pill--acc">Academic</span>' in card
    description = re.search(r"<p>(We build robots.*?)</p>", card).group(1)
    assert len(description) <= 120 and description.endswith("…")
    assert "Thursdays 6 PM, Woodward 128" in card
    assert "0 members" in card


def test_a_card_with_no_description_or_meeting_info_omits_those_lines(client):
    club("Bare Club")
    card = section(page(client), '<li class="cc-club-card">')
    assert card.count("<p") == 1 and "0 members" in card  # just the member count


def test_choosing_an_interest_shows_only_that_category_without_the_home_sections(client):
    club("Painters", category="arts")
    club("Runners", category="sports")
    event(club("Dancers", category="arts"), timedelta(days=1))
    html = page(client, category="arts")
    assert card_names(html) == ["Dancers", "Painters"]
    assert "Featured this week" not in html and "Browse by interest" not in html
    assert '<h2 id="all-clubs-heading">Arts clubs</h2>' in html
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


def test_the_query_count_does_not_grow_with_the_number_of_clubs_or_events(client):
    def queries():
        with CaptureQueriesContext(connection) as captured:
            assert client.get(URL).status_code == 200
        return len(captured)

    # Events at resources and buildings, so a missing select_related would show up
    # as one extra query per card.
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
    event(club("One", category="arts"), timedelta(hours=1), capacity=5, resource=room)
    small = queries()
    for i in range(30):
        c = club(category=["arts", "sports", "faith"][i % 3], description="About us")
        event(c, timedelta(hours=i + 2), capacity=5, resource=room, building=building)
    assert queries() == small


def test_a_filtered_page_does_not_run_the_featured_and_tile_queries(client):
    event(club("One", category="arts"), timedelta(hours=1), capacity=5)

    def queries(**params):
        with CaptureQueriesContext(connection) as captured:
            assert client.get(URL, params).status_code == 200
        return len(captured)

    home = queries()
    assert queries(category="arts") < home
    assert queries(q="one") < home


# --- the carousel script -------------------------------------------------------------------------------


def test_clubs_js_is_deferred_and_only_adds_buttons(client):
    html = page(client)
    assert re.search(r'<script src="[^"]*clubs\.js" defer></script>', html)
    assert "data-carousel-controls hidden" not in CLUBS_JS  # markup keeps them hidden, JS shows
    assert "controls.hidden = track.scrollWidth <= track.clientWidth + 1;" in CLUBS_JS
    assert "track.scrollBy(" in CLUBS_JS
    assert 'matchMedia("(prefers-reduced-motion: reduce)")' in CLUBS_JS
    assert 'behavior: reduced.matches ? "auto" : "smooth"' in CLUBS_JS
    assert "prev.disabled" in CLUBS_JS and "next.disabled" in CLUBS_JS


# --- CSS contract: three bugs a real browser found ----------------------------------------------


def rule(selector):
    """The declarations of the first rule in site.css whose selector is exactly ``selector``."""
    start = SITE.index("\n" + selector + " {")
    open_at = SITE.index("{", start)
    return SITE[open_at + 1 : SITE.index("}", open_at)]


def test_hidden_means_hidden_even_for_components_that_set_display():
    # .cc-carousel-buttons and .cc-seg set display, which beats the browser's own
    # [hidden] rule; the buttons were visible (and dead) with JavaScript off.
    assert "display: none !important;" in rule("[hidden]")


def test_the_carousels_hidden_spans_cannot_stretch_the_page_sideways():
    # The "View club" buttons hold absolutely positioned visually-hidden text. With no
    # positioned ancestor it escaped the strip's clipping: 1701px of sideways scroll
    # at 390px wide.
    assert "position: relative;" in rule(".cc-carousel")


def test_the_clubs_page_can_shrink_to_the_viewport_inside_main():
    assert "min-width: 0;" in rule(".cc-page.cc-clubs")

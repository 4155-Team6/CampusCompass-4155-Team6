"""Phase 18 task 7 / Phase 19b / Phase 20k: the Clubs home (resources.club_pages.club_list,
templates/resources/club_list.html and _club_tile.html, docs/redesign/Clubs-Home.dc.html): search and
interest chips, the Featured row, club cards with Join / Joined / Requested and the next event, paging
and empty states."""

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

from resources.models import Building, Club, Event, Resource

ROOT = Path(settings.BASE_DIR)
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
    return re.findall(r'class="cc-ctile-link"[^>]*>([^<]+)</a>', grid)


# --- the page ------------------------------------------------------------------------


def test_the_home_has_the_title_a_get_search_with_a_label_and_the_register_link(client):
    html = page(client)
    assert "<h1>Clubs</h1>" in html and "Find a club, see what it is doing this week" in html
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
    assert re.search(r"Practice, \w{3} \d{1,2}:\d{2} [AP]M", card)


def test_a_card_with_no_event_says_so_and_shows_no_description(client):
    club("Bare Club", description="A long description that the board's cards do not show")
    card = tile(page(client), "Bare Club")
    assert "No upcoming events" in card and "A long description" not in card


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


def test_featured_is_four_clubs_with_a_public_event_this_week_soonest_first(client):
    for i in range(6):
        event(club(f"Week {i}"), timedelta(days=1, hours=i))
    event(club("Next month"), timedelta(days=20))
    event(club("Hush"), timedelta(days=1), members_only=True)
    featured = section(page(client), 'aria-labelledby="featured-heading"')
    names = re.findall(r'class="cc-ctile-link"[^>]*>([^<]+)</a>', featured)
    assert names == ["Week 0", "Week 1", "Week 2", "Week 3"]


def test_with_nothing_featured_the_row_says_so_and_a_filter_hides_it(client):
    club("Quiet")
    assert "No clubs have an event in the next 7 days." in page(client)
    assert "Featured this week" not in page(client, q="quiet")


# --- the header -----------------------------------------------------------------------------------


def test_my_clubs_is_a_header_button_only_when_signed_in(client):
    club("Any")
    assert 'href="/profile/clubs/"' not in section(page(client), '<header class="cc-clubs-head">')
    client.force_login(User.objects.create_user(username="me"))
    assert 'href="/profile/clubs/">My clubs' in section(
        page(client), '<header class="cc-clubs-head">'
    )


def test_the_old_carousel_and_interest_tiles_are_gone(client):
    club("Any", category="arts")
    html = page(client)
    for gone in ("Browse by interest", "data-carousel", "clubs.js", "cc-interest"):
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

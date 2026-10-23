"""Phase 19i: the Profile page's My clubs (4 + View all) and My events (next 3), and /profile/clubs/."""

import re
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from resources import my_clubs
from resources.clubs import add_member, approve_club, register_club, request_to_join
from resources.events import register_for_event
from resources.models import Club, ClubMembership, Event, EventRegistration

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def make_user(name):
    return get_user_model().objects.create_user(username=name, password="pw")


def make_club(name, founder=None):
    slug = name.lower().replace(" ", "-")
    founder = founder or make_user(f"{slug}-founder")
    club = register_club(user=founder, name=name)
    approve_club(club, approved_by=make_user(f"{slug}-admin"))
    return club, founder


def join_as(user, name, title="Member"):
    club, founder = make_club(name)
    add_member(actor=founder, club=club, user=user, role=club.roles.get(title=title))
    return club


@pytest.fixture
def me(client):
    account = make_user("me")
    client.force_login(account)
    return account


def profile(client):
    return client.get(reverse("profile")).content.decode()


def my_clubs_section(content):
    start = content.index("<h2>My clubs</h2>")
    return content[start : content.index("</section>", start)]


def names_in(section):
    return re.findall(r'<a href="/clubs/\d+/">([^<]+)</a>', section)


# --- Profile: at most four, ordered ------------------------------------------------------------


def test_the_profile_lists_at_most_four_clubs_and_view_all_only_above_four(client, me):
    for index in range(4):
        join_as(me, f"Club {index}")
    section = my_clubs_section(profile(client))
    assert len(names_in(section)) == 4 and "View all" not in section
    join_as(me, "Club 4")
    section = my_clubs_section(profile(client))
    assert len(names_in(section)) == 4
    assert f'<a class="cc-link-strong" href="{reverse("my_clubs")}">View all (5)</a>' in section


def test_exactly_four_clubs_shows_no_view_all_link(client, me):
    for index in range(4):
        join_as(me, f"Club {index}")
    assert reverse("my_clubs") not in profile(client)


def test_pending_requests_come_first_then_role_then_name(client, me):
    join_as(me, "Zebra Members", "Member")
    join_as(me, "Alpha Members", "Member")
    join_as(me, "Mid Treasurer", "Treasurer")
    club, _ = make_club("Pending Pals")
    request_to_join(user=me, club=club)
    president, _ = make_club("Zulu President", founder=me)
    section = my_clubs_section(profile(client))
    assert names_in(section) == ["Pending Pals", "Zulu President", "Mid Treasurer", "Alpha Members"]
    # the page itself puts the fifth (Zebra Members) behind View all
    assert "View all (5)" in section and "Zebra Members" not in section


def test_the_full_ordering_on_the_ordered_queryset(me):
    join_as(me, "B Member", "Member")
    join_as(me, "A Member", "Member")
    join_as(me, "C Vice", "Vice President")
    pending, _ = make_club("D Pending")
    request_to_join(user=me, club=pending)
    club, _ = make_club("E Boss", founder=me)
    ordered = [m.club.name for m in my_clubs.membership_queryset(me)]
    assert ordered == ["D Pending", "E Boss", "C Vice", "A Member", "B Member"]


def test_name_order_ignores_case(me):
    join_as(me, "banana club")
    join_as(me, "Apple Club")
    join_as(me, "cherry club")
    assert [m.club.name for m in my_clubs.membership_queryset(me)] == [
        "Apple Club",
        "banana club",
        "cherry club",
    ]


def test_officer_and_pending_pills_and_the_role_line(client, me):
    join_as(me, "Led Club", "Vice President")
    join_as(me, "Plain Club", "Member")
    pending, _ = make_club("Asked Club")
    request_to_join(user=me, club=pending)
    section = my_clubs_section(profile(client))

    def row(name):
        begin = section.rindex('<li class="cc-clubrow">', 0, section.index(f">{name}</a>"))
        return section[begin : section.index("</li>", begin)]

    assert "Vice President" in row("Led Club") and ">Officer</span>" in row("Led Club")
    assert "Request pending" in row("Asked Club") and ">Pending</span>" in row("Asked Club")
    plain = row("Plain Club")
    assert "Member" in plain and "Officer" not in plain and "Pending" not in plain


def test_manage_links_only_for_the_clubs_the_rule_allows(client, me):
    led, _ = make_club("Led Club", founder=me)
    other = join_as(me, "Other Club")
    section = my_clubs_section(profile(client))
    assert f'href="/clubs/{led.pk}/#manage"' in section
    assert f'href="/clubs/{other.pk}/#manage"' not in section


def test_browse_clubs_empty_state_and_clubs_i_registered_stay(client, me):
    content = profile(client)
    assert (
        'href="/clubs/">Browse clubs</a>' in content and "You're not in any clubs yet." in content
    )
    assert "View all" not in content
    make_club("Mine To Run", founder=me)
    content = profile(client)
    assert "Clubs I registered" in content and "Approved" in content


# --- Profile: My events ----------------------------------------------------------------------------


def make_event(club, title, hours, **extra):
    now = timezone.now()
    fields = {
        "club": club,
        "created_by": club.submitted_by,
        "title": title,
        "start_time": now + timedelta(hours=hours),
        "end_time": now + timedelta(hours=hours + 1),
        "waitlist_cap": 5,
        "capacity": 50,
    }
    fields.update(extra)
    return Event.objects.create(**fields)


def test_my_events_shows_the_next_three_and_links_to_my_events(client, me):
    club, _ = make_club("Event Club")
    for index in range(5):
        register_for_event(user=me, event=make_event(club, f"Event {index}", 10 + index * 5))
    content = profile(client)
    section = content[content.index('id="my-events-heading"') :][:3000]
    titles = re.findall(r'<a href="/events/\d+/">([^<]+)</a>', section)
    assert titles == ["Event 0", "Event 1", "Event 2"]
    assert f'href="{reverse("my_events")}">See all</a>' in section
    assert "Event 3" not in section


def test_my_events_skips_past_cancelled_waitlisted_and_other_peoples_events(client, me):
    club, _ = make_club("Event Club")
    other = make_user("other")
    ok = make_event(club, "Counts", 8)
    register_for_event(user=me, event=ok)
    past = make_event(club, "Already over", -5, end_time=timezone.now() - timedelta(hours=3))
    EventRegistration.objects.create(user=me, event=past, status="registered")
    gone = make_event(club, "Called off", 6, status=Event.Status.CANCELLED)
    EventRegistration.objects.create(user=me, event=gone, status="registered")
    full = make_event(club, "Waitlist only", 7)
    EventRegistration.objects.create(user=me, event=full, status="waitlisted", waitlist_position=1)
    register_for_event(user=other, event=make_event(club, "Not mine", 9))
    section = profile(client)[profile(client).index('id="my-events-heading"') :][:3000]
    assert "Counts" in section
    for hidden in ("Already over", "Called off", "Waitlist only", "Not mine"):
        assert hidden not in section


def test_my_events_empty_state_links_to_events(client, me):
    content = profile(client)
    section = content[content.index('id="my-events-heading"') :][:1200]
    assert (
        "Nothing coming up." in section
        and f'href="{reverse("events")}">Find an event</a>' in section
    )


def test_the_my_events_view_and_page_are_unchanged(client, me):
    assert client.get(reverse("my_events")).status_code == 200
    assert reverse("my_events") == "/events/mine/"


def test_the_profile_query_count_is_constant_with_3_and_with_30_of_each(client, me):
    club, _ = make_club("Event Club")

    def grow(clubs, events, start):
        for index in range(clubs):
            join_as(me, f"Club {start + index}")
        for index in range(events):
            register_for_event(
                user=me, event=make_event(club, f"E{start + index}", 5 + start + index)
            )

    grow(4, 4, 0)
    client.get(reverse("profile"))
    with CaptureQueriesContext(connection) as few:
        client.get(reverse("profile"))
    grow(26, 26, 4)
    with CaptureQueriesContext(connection) as many:
        client.get(reverse("profile"))
    assert len(many) == len(few)


# --- /profile/clubs/ --------------------------------------------------------------------------------


def test_the_page_needs_sign_in_and_keeps_the_url_name(client):
    response = Client().get(reverse("my_clubs"))
    assert (
        response.status_code == 302
        and "/accounts/login/?next=/profile/clubs/" in response["Location"]
    )
    assert reverse("my_clubs") == "/profile/clubs/"


def test_the_page_lists_every_club_as_the_shared_card_with_role_and_status(client, me):
    join_as(me, "Robotics Club", "Vice President")
    join_as(me, "Chess Club", "Member")
    pending, _ = make_club("Garden Club")
    request_to_join(user=me, club=pending)
    content = client.get(reverse("my_clubs")).content.decode()
    assert content.count('<li class="cc-club-card">') == 3
    assert (
        content.index("Garden Club") < content.index("Robotics Club") < content.index("Chess Club")
    )
    assert "Request pending" in content and ">Pending</span>" in content
    assert "Vice President" in content and ">Officer</span>" in content
    assert ">Member</span>" in content
    assert re.search(r"\d+ members?", content)  # the Browse clubs card's own member count
    assert f'href="{reverse("profile")}">‹ Back to profile</a>' in content
    assert 'href="/clubs/">Browse clubs</a>' in content


def test_my_clubs_draws_its_card_from_the_shared_partial_not_a_copy():
    """Phase 20k: the Clubs home moved to its own card (_club_tile.html, Clubs-Home board); My clubs
    keeps the shared _club_card.html partial and does not copy its markup."""
    from pathlib import Path

    from django.conf import settings

    root = Path(settings.BASE_DIR) / "resources" / "templates" / "resources"
    mine = (root / "my_clubs.html").read_text()
    assert '{% include "resources/_club_card.html"' in mine
    assert 'class="cc-club-card"' not in mine
    assert '{% include "resources/_club_tile.html"' in (root / "club_list.html").read_text()


def test_the_page_paginates_at_12(client, me):
    for index in range(14):
        join_as(me, f"Club {index:02}")
    first = client.get(reverse("my_clubs")).content.decode()
    assert first.count('<li class="cc-club-card">') == 12
    assert 'href="?page=2" rel="next">Next</a>' in first and "Page 1 of 2" in first
    second = client.get(reverse("my_clubs"), {"page": 2}).content.decode()
    assert second.count('<li class="cc-club-card">') == 2
    assert 'href="?page=1" rel="prev">Previous</a>' in second
    junk = client.get(reverse("my_clubs"), {"page": "banana"}).content.decode()
    assert (
        junk.count('<li class="cc-club-card">') == 12
    )  # a bad page number is page 1, not an error


def test_the_page_empty_state_links_to_browse_clubs(client, me):
    content = client.get(reverse("my_clubs")).content.decode()
    assert "You're not in any clubs yet." in content
    assert f'href="{reverse("club_list")}">Browse clubs</a>' in content
    assert "cc-club-card" not in content


def test_the_page_only_shows_the_viewers_own_clubs(client, me):
    join_as(make_user("someone"), "Not Mine Club")
    join_as(me, "Mine Club")
    content = client.get(reverse("my_clubs")).content.decode()
    assert "Mine Club" in content and "Not Mine Club" not in content


def test_the_page_query_count_is_constant_with_3_and_with_30_memberships(client, me):
    for index in range(3):
        join_as(me, f"Club {index}")
    client.get(reverse("my_clubs"))
    with CaptureQueriesContext(connection) as few:
        client.get(reverse("my_clubs"))
    for index in range(3, 30):
        join_as(me, f"Club {index}")
    # page 1 holds 12 either way; also compare a full page with a 3-card page
    with CaptureQueriesContext(connection) as many:
        client.get(reverse("my_clubs"))
    assert ClubMembership.objects.filter(user=me).count() == 30
    assert len(many) == len(few)


def test_the_page_is_read_only(client, me):
    join_as(me, "Some Club")
    before = ClubMembership.objects.count()
    assert client.post(reverse("my_clubs")).status_code == 405
    client.get(reverse("my_clubs"))
    assert ClubMembership.objects.count() == before and Club.objects.count() >= 1

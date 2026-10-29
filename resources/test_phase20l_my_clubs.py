"""Phase 20l: My clubs filter chips (docs/redesign/My-Clubs.dc.html): ?filter= links with counts,
safe against unknown values, with paging that keeps the filter."""

import re

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from resources import bans, my_clubs
from resources.clubs import request_to_join
from resources.models import ClubMembership
from resources.test_phase19i_my_clubs import join_as, make_club, make_user

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def me(client):
    account = make_user("me")
    client.force_login(account)
    return account


def get(client, **params):
    response = client.get(reverse("my_clubs"), params)
    assert response.status_code == 200
    return response.content.decode()


def names(html):
    return re.findall(r'class="cc-ctile-link"[^>]*>([^<]+)</a>', html)


def chips(html):
    nav = html[html.index('aria-label="Filter my clubs"') :]
    nav = nav[: nav.index("</nav>")]
    return [
        (label, int(count), 'aria-current="true"' in tag, href.replace("&amp;", "&"))
        for tag, href, label, count in re.findall(
            r'(<a class="cc-chip" href="([^"]*)"[^>]*>)([^<]+?) <span class="cc-myclubs-count">(\d+)</span>',
            nav,
        )
    ]


@pytest.fixture
def mixed(me):
    """2 clubs I lead (President, Officer), 3 I am a plain member of, 1 pending, 1 removed."""
    join_as(me, "Lead One", "President")
    join_as(me, "Lead Two", "Officer")
    for name in ("Plain A", "Plain B", "Plain C"):
        join_as(me, name, "Member")
    pending, _ = make_club("Waiting Club")
    request_to_join(user=me, club=pending)
    left = join_as(me, "Left Club", "Member")
    ClubMembership.objects.filter(user=me, club=left).update(status="removed", role=None)
    return me


def test_the_chips_show_counts_and_mark_the_current_one(client, mixed):
    assert chips(get(client)) == [
        ("All", 7, True, "/profile/clubs/"),
        ("I lead", 2, False, "?filter=lead"),
        ("Member", 3, False, "?filter=member"),
        ("Pending", 1, False, "?filter=pending"),
    ]
    marked = [label for label, _, current, _ in chips(get(client, filter="member")) if current]
    assert marked == ["Member"]


def test_the_header_count_is_all_my_clubs(client, mixed):
    assert "7 clubs" in get(client, filter="pending")


@pytest.mark.parametrize(
    "value,expected",
    [
        ("lead", ["Lead One", "Lead Two"]),
        ("member", ["Plain A", "Plain B", "Plain C"]),
        ("pending", ["Waiting Club"]),
    ],
)
def test_each_filter_lists_only_its_group(client, mixed, value, expected):
    assert names(get(client, filter=value)) == expected


def test_all_lists_everything_including_a_removed_membership(client, mixed):
    listed = names(get(client))
    assert len(listed) == 7 and "Left Club" in listed
    for value in ("lead", "member", "pending"):
        assert "Left Club" not in names(get(client, filter=value))


@pytest.mark.parametrize(
    "junk", ["", "all", "LEAD", "lead;drop table", "%00", "x" * 500, "lead,member"]
)
def test_an_unknown_filter_means_all_and_never_errors(client, mixed, junk):
    html = get(client, filter=junk)
    assert len(names(html)) == 7
    assert [label for label, _, current, _ in chips(html) if current] == ["All"]


def test_a_member_with_no_role_counts_as_a_member_not_a_leader(me):
    club, _ = make_club("Roleless")
    ClubMembership.objects.create(user=me, club=club, role=None, status="active")
    counts = my_clubs.filter_counts(me)
    assert (counts["all"], counts["lead"], counts["member"], counts["pending"]) == (1, 0, 1, 0)


def test_a_role_with_any_manage_flag_is_a_leader(me):
    club, _ = make_club("Flagged")
    role = club.roles.get(title="Member")
    role.can_post_announcements = True
    role.save()
    ClubMembership.objects.create(user=me, club=club, role=role, status="active")
    counts = my_clubs.filter_counts(me)
    assert (counts["lead"], counts["member"]) == (1, 0)


def test_paging_keeps_the_filter_in_both_directions(client, me):
    for index in range(14):
        join_as(me, f"Member Club {index:02}", "Member")
    join_as(me, "Boss Club", "President")
    first = get(client, filter="member")
    assert len(names(first)) == 12 and "Page 1 of 2" in first
    assert 'href="?filter=member&amp;page=2" rel="next"' in first
    second = get(client, filter="member", page=2)
    assert len(names(second)) == 2 and 'href="?filter=member&amp;page=1" rel="prev"' in second
    assert "Boss Club" not in first + second
    # the chips on page 2 still link to the groups, not to page 2 of them
    assert ("I lead", 1, False, "?filter=lead") in chips(second)


def test_an_empty_group_says_so_and_offers_all(client, me):
    join_as(me, "Only Member", "Member")
    html = get(client, filter="lead")
    assert "None of your clubs are in this group." in html
    assert f'href="{reverse("my_clubs")}">Show all 1</a>' in html
    assert "You're not in any clubs yet." not in html


def test_with_no_clubs_there_are_no_chips_and_the_old_empty_state(client, me):
    html = get(client)
    assert "Filter my clubs" not in html and "You're not in any clubs yet." in html
    assert "None of your clubs" not in get(client, filter="lead")


def test_pending_clubs_the_viewer_registered_are_not_memberships(client, me):
    from resources.clubs import register_club

    register_club(user=me, name="My Own Pending")
    assert "Filter my clubs" not in get(client) and my_clubs.filter_counts(me)["all"] == 0


def test_the_card_shows_the_next_public_event(client, me):
    from datetime import timedelta

    from django.utils import timezone

    from resources.models import Event

    club = join_as(me, "Eventful", "Member")
    soon = timezone.now() + timedelta(days=2)
    Event.objects.create(
        club=club, title="Open mic", start_time=soon, end_time=soon + timedelta(hours=1)
    )
    Event.objects.create(
        club=club,
        title="Members only",
        members_only=True,
        start_time=soon - timedelta(hours=1),
        end_time=soon,
    )
    html = get(client)
    assert "Open mic, " in html and "Members only" not in html


def test_the_query_count_stays_flat_with_the_filter(client, me):
    for index in range(3):
        join_as(me, f"Club {index}", "Member")
    get(client, filter="member")
    bans.suspended_user_ids()  # warm the 30-second cache so a slow test does not count its refill
    with CaptureQueriesContext(connection) as few:
        get(client, filter="member")
    for index in range(3, 30):
        join_as(me, f"Club {index}", "Member" if index % 2 else "Officer")
    bans.suspended_user_ids()
    with CaptureQueriesContext(connection) as many:
        get(client, filter="member")
    assert len(many) == len(few)

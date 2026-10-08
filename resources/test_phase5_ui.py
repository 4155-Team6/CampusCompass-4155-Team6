"""Group B's Phase 5/6 leftovers (10-phase7-plan.md, Phase L): the
notification bell's list, the 2-hour "recent" window for tips in Near Me
and on resource pages, and the "Awaiting a new president" label on /clubs/.

In their own file (not appended to tests.py) so this work merges without an
end-of-file conflict. Users have no password (force_login), which keeps the
suite fast.
"""

import datetime
import re
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from resources import ranking
from resources.clubs import leave_club, seed_default_roles
from resources.models import Category, Club, ClubMembership, Notification, Resource, Tip
from resources.student_views import NOTIFICATIONS_PAGE_SIZE, safe_site_path

ROW = '<li class="cc-notify-row"'


def _user(username):
    return get_user_model().objects.create_user(username=username)


def _notify_at(user, minutes_ago, *, type="club", message=None, link_url=""):
    """A notification with a fixed ``created_at``, so ordering is deterministic."""
    row = Notification.objects.create(
        user=user, type=type, message=message or f"note {minutes_ago}", link_url=link_url
    )
    when = timezone.now() - datetime.timedelta(minutes=minutes_ago)
    Notification.objects.filter(pk=row.pk).update(created_at=when)
    row.refresh_from_db()
    return row


def _row_ids(content):
    return [int(pk) for pk in re.findall(r'<li class="cc-notify-row" data-id="(\d+)"', content)]


def _main(content):
    return content[content.index("<main>") : content.index("</main>")]


# --- L1. Notification bell list ---------------------------------------------


@pytest.mark.django_db
def test_bell_lists_20_newest_first_then_loads_the_rest_and_says_thats_everything(client):
    user = _user("bell-owner")
    rows = [_notify_at(user, minutes) for minutes in range(25)]  # rows[0] is newest
    client.force_login(user)

    first = client.get(reverse("notifications")).content.decode()
    assert _row_ids(first) == [row.pk for row in rows[:NOTIFICATIONS_PAGE_SIZE]]
    twentieth = rows[NOTIFICATIONS_PAGE_SIZE - 1]
    assert f'href="?before={twentieth.pk}" data-cc-load-older>Load older</a>' in first
    assert "That's everything." not in first

    older = client.get(reverse("notifications"), {"before": twentieth.pk}).content.decode()
    assert _row_ids(older) == [row.pk for row in rows[NOTIFICATIONS_PAGE_SIZE:]]
    assert "data-cc-load-older" not in older
    assert "That's everything." in older


@pytest.mark.django_db
def test_bell_partial_returns_only_rows_and_footer(client):
    user = _user("bell-partial")
    rows = [_notify_at(user, minutes) for minutes in range(22)]
    client.force_login(user)
    anchor = rows[NOTIFICATIONS_PAGE_SIZE - 1]

    content = client.get(
        reverse("notifications"), {"before": anchor.pk, "partial": "1"}
    ).content.decode()

    assert "<html" not in content and "<nav" not in content
    assert _row_ids(content) == [rows[20].pk, rows[21].pk]
    assert 'id="cc-notify-foot"' in content
    assert "That's everything." in content


@pytest.mark.django_db
def test_bell_pages_by_created_at_then_id_when_times_tie(client):
    user = _user("bell-ties")
    rows = [_notify_at(user, 5) for _ in range(NOTIFICATIONS_PAGE_SIZE + 1)]
    same_time = rows[0].created_at
    Notification.objects.filter(user=user).update(created_at=same_time)
    client.force_login(user)
    newest_id_first = sorted((row.pk for row in rows), reverse=True)

    first = client.get(reverse("notifications")).content.decode()
    assert _row_ids(first) == newest_id_first[:NOTIFICATIONS_PAGE_SIZE]
    older = client.get(
        reverse("notifications"), {"before": newest_id_first[NOTIFICATIONS_PAGE_SIZE - 1]}
    ).content.decode()
    assert _row_ids(older) == newest_id_first[NOTIFICATIONS_PAGE_SIZE:]


@pytest.mark.django_db
def test_bell_never_shows_or_pages_from_another_users_rows(client):
    mine = _user("bell-mine")
    theirs = _user("bell-theirs")
    _notify_at(mine, 1, message="Mine only")
    other = _notify_at(theirs, 2, message="Someone else's secret")
    client.force_login(mine)

    content = client.get(reverse("notifications")).content.decode()
    assert "Mine only" in content
    assert "Someone else" not in content
    assert client.get(reverse("notifications"), {"before": other.pk}).status_code == 404
    assert client.get(reverse("notifications"), {"before": "abc"}).status_code == 404
    assert client.get(reverse("notifications"), {"before": "999999"}).status_code == 404


@pytest.mark.django_db
def test_bell_is_signed_in_only_and_get_only(client):
    response = client.get(reverse("notifications"))
    assert response.status_code == 302
    assert response.url.startswith("/accounts/login/?next=/notifications/")
    client.force_login(_user("bell-methods"))
    assert client.post(reverse("notifications")).status_code == 405


@pytest.mark.django_db
def test_bell_empty_state(client):
    client.force_login(_user("bell-empty"))
    content = _main(client.get(reverse("notifications")).content.decode())
    assert "Nothing here yet. Club and event updates will show up here, newest first." in content
    assert ROW not in content
    assert "data-cc-load-older" not in content


@pytest.mark.django_db
def test_bell_message_is_escaped_and_only_site_paths_link(client):
    user = _user("bell-links")
    _notify_at(user, 1, message="<b>x</b>")
    _notify_at(user, 2, message="protocol relative", link_url="//evil.example")
    _notify_at(user, 3, message="other site", link_url="https://evil.example")
    _notify_at(user, 4, message="backslash", link_url="/\\evil.example")
    _notify_at(user, 5, message="script", link_url="javascript:alert(1)")
    _notify_at(user, 6, message="our club", link_url="/clubs/1/")
    client.force_login(user)

    content = _main(client.get(reverse("notifications")).content.decode())

    assert "&lt;b&gt;x&lt;/b&gt;" in content
    assert "<b>x</b>" not in content
    for bad in ("evil.example", "javascript:"):
        assert bad not in content
    assert '<a href="/clubs/1/">our club</a>' in content
    assert content.count("<a href=") == 1


def test_safe_site_path():
    assert safe_site_path("/events/3/") == "/events/3/"
    for bad in ("", None, "//evil.example", "/\\evil.example", "https://x.example/", "clubs/1/"):
        assert safe_site_path(bad) == ""
    assert safe_site_path("/\t/evil.example") == ""


@pytest.mark.django_db
@pytest.mark.parametrize(
    "type, icon",
    [
        ("club", "i-crown"),
        ("president_nominated", "i-crown"),
        ("event_waitlist_promoted", "i-up"),
        ("waitlist", "i-up"),
        ("event_cancelled", "i-calx"),
        ("club_joined", "i-usercheck"),
        ("report", "i-bell"),
    ],
)
def test_bell_icon_follows_the_notification_type(client, type, icon):
    user = _user(f"bell-icon-{type}")
    _notify_at(user, 1, type=type)
    client.force_login(user)
    content = _main(client.get(reverse("notifications")).content.decode())
    assert re.findall(r'data-icon="([\w-]+)"', content) == [icon]


@pytest.mark.django_db
def test_nominee_sees_group_ds_nomination_with_the_crown(client):
    """Group D's leave_club starts succession and calls notify(); the bell
    shows it to the nominee and to nobody else."""
    club = Club.objects.create(name="Robotics", status=Club.Status.APPROVED)
    seed_default_roles(club)
    president, officer = _user("pres-l1"), _user("officer-l1")
    for user, rank in ((president, 1), (officer, 3)):
        ClubMembership.objects.create(
            user=user, club=club, role=club.roles.get(rank=rank), status="active"
        )

    leave_club(user=president, club=club)

    client.force_login(officer)
    content = _main(client.get(reverse("notifications")).content.decode())
    assert "nominated as president of Robotics" in content
    assert re.findall(r'data-icon="([\w-]+)"', content) == ["i-crown"]
    client.force_login(president)
    assert ROW not in client.get(reverse("notifications")).content.decode()


@pytest.mark.django_db
def test_bell_page_has_no_unread_count_and_writes_nothing(client):
    user = _user("bell-readonly")
    _notify_at(user, 1)
    client.force_login(user)
    before = list(Notification.objects.values_list("pk", "type", "message", "created_at"))
    content = _main(client.get(reverse("notifications")).content.decode())
    assert "<form" not in content
    assert "unread" not in content.lower()
    assert list(Notification.objects.values_list("pk", "type", "message", "created_at")) == before


# --- L3 (owner decision C2). Only recent tips count -------------------------

_ORIGIN = (Decimal("35.305808"), Decimal("-80.732184"))


def _resource(name):
    food, _ = Category.objects.get_or_create(name="Food", defaults={"rank_tier": 2})
    resource = Resource.objects.create(
        name=name, latitude=Decimal("35.306500"), longitude=_ORIGIN[1]
    )
    resource.categories.add(food)
    return resource


def _tip_at(resource, minutes_ago, signal, user=None):
    user = user or get_user_model().objects.get_or_create(username="tipper-l3")[0]
    tip = Tip.objects.create(user=user, resource=resource, availability_signal=signal)
    when = timezone.now() - datetime.timedelta(minutes=minutes_ago)
    Tip.objects.filter(pk=tip.pk).update(created_at=when)
    return tip


def test_recent_tip_window_is_two_hours():
    assert ranking.RECENT_TIP_WINDOW == datetime.timedelta(hours=2)


@pytest.mark.django_db
def test_recent_full_tip_scores_13_below_recent_empty_and_old_tips_score_nothing():
    full, empty, stale, _untipped = (
        _resource("Full café"),
        _resource("Empty café"),
        _resource("Stale café"),
        _resource("Quiet café"),
    )
    _tip_at(full, 10, "full")
    _tip_at(empty, 10, "empty")
    _tip_at(stale, 180, "full")

    ranked = {r.resource.name: r for r in ranking.rank_resources(*_ORIGIN)}

    assert ranked["Full café"].availability == "full"
    assert ranked["Empty café"].availability == "empty"
    assert ranked["Empty café"].score - ranked["Full café"].score == pytest.approx(13)
    assert ranked["Stale café"].availability is None
    assert ranked["Stale café"].score == pytest.approx(ranked["Quiet café"].score)


@pytest.mark.django_db
def test_a_new_tip_inside_the_window_wins_over_an_older_one_outside_it():
    cafe = _resource("Café")
    _tip_at(cafe, 300, "empty")
    _tip_at(cafe, 30, "full")
    assert ranking.latest_availability(cafe) == "full"


@pytest.mark.django_db
def test_window_edges_with_a_fixed_now():
    cafe = _resource("Edge café")
    tip = _tip_at(cafe, 0, "empty")
    tip.refresh_from_db()
    inside = tip.created_at + datetime.timedelta(hours=1, minutes=59)
    outside = tip.created_at + datetime.timedelta(hours=2, minutes=1)

    assert ranking.latest_availability(cafe, inside) == "empty"
    assert ranking.latest_availability(cafe, outside) is None
    by_name = {r.resource.name: r for r in ranking.rank_resources(*_ORIGIN, now=inside)}
    assert by_name["Edge café"].availability == "empty"
    by_name = {r.resource.name: r for r in ranking.rank_resources(*_ORIGIN, now=outside)}
    assert by_name["Edge café"].availability is None


@pytest.mark.django_db
def test_ranking_stays_three_queries_with_tips_on_every_resource(django_assert_max_num_queries):
    resources = [_resource(f"Spot {i}") for i in range(12)]
    for i, resource in enumerate(resources):
        _tip_at(resource, i * 20, ("empty", "moderate", "full")[i % 3])
    with django_assert_max_num_queries(3):
        ranked = ranking.rank_resources(*_ORIGIN)
    assert len(ranked) == 12
    recent = {r.resource.name for r in ranked if r.availability}
    assert recent == {f"Spot {i}" for i in range(6)}  # 0..100 minutes old


@pytest.mark.django_db
def test_resource_page_shows_only_a_tip_from_the_last_two_hours(client):
    resource = _resource("Lounge")
    _tip_at(resource, 180, "full")
    client.force_login(_user("viewer-l3"))
    url = reverse("resource_detail", args=[resource.pk])
    assert "Latest tip" not in _main(client.get(url).content.decode())

    _tip_at(resource, 30, "moderate")
    content = _main(client.get(url).content.decode())
    assert "Latest tip" in content
    assert Tip(availability_signal="moderate").get_availability_signal_display() in content
    assert "tipper-l3" not in content


# --- L5. Club list label -----------------------------------------------------


@pytest.mark.django_db
def test_club_list_marks_clubs_awaiting_a_new_president(client):
    Club.objects.create(name="Chess", status=Club.Status.APPROVED)
    Club.objects.create(
        name="Debate", status=Club.Status.APPROVED, awaiting_president_confirmation=True
    )
    content = _main(client.get(reverse("club_list")).content.decode())
    rows = {
        name: row
        for row in content.split("<li>")[1:]
        for name in ("Chess", "Debate")
        if f">{name}</a>" in row
    }
    assert "Awaiting a new president" in rows["Debate"]
    assert "Awaiting a new president" not in rows["Chess"]


@pytest.mark.django_db
def test_club_list_label_follows_group_ds_succession(client):
    club = Club.objects.create(name="Hiking", status=Club.Status.APPROVED)
    seed_default_roles(club)
    president = _user("pres-l5")
    ClubMembership.objects.create(
        user=president, club=club, role=club.roles.get(rank=1), status="active"
    )
    assert "Awaiting a new president" not in client.get(reverse("club_list")).content.decode()
    leave_club(user=president, club=club)
    assert "Awaiting a new president" in client.get(reverse("club_list")).content.decode()

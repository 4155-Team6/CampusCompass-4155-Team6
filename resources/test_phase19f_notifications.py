"""Phase 19f C (Group B): the Notifications rail, unread tint and Mark all as read.

docs/pipeline/group-b/17-phase19-remaining-plan.md Phase 3. The badge
contract from PR #55 is unchanged: a GET still resets notifications_seen_at;
the previous value only tints this visit's rows (and travels as ?since=).
Tips are counted in the rail only, never on the bell.
"""

import datetime
import re
from decimal import Decimal
from urllib.parse import urlencode

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from resources.models import Building, Favorite, Notification, NotificationState, Resource, Tip
from resources.notification_display import kind_of, unread_counts
from resources.notifications import unread_updates_count

User = get_user_model()


def _user(username="notified19"):
    return User.objects.create_user(username=username)


def _note(user, type_, at, message=None, link_url=""):
    note = Notification.objects.create(
        user=user, type=type_, message=message or f"{type_} row", link_url=link_url
    )
    Notification.objects.filter(pk=note.pk).update(created_at=at)
    return note


def _scenario():
    """The plan's fixture: seen at T, three newer rows and two older ones."""
    user = _user()
    seen = timezone.now() - datetime.timedelta(hours=1)
    NotificationState.objects.create(user=user, notifications_seen_at=seen)
    minute = datetime.timedelta(minutes=1)
    _note(user, "waitlist", seen + minute)
    _note(user, "event_cancelled", seen + 2 * minute)
    _note(user, "president_nominated", seen + 3 * minute)
    _note(user, "club_approved", seen - datetime.timedelta(days=1))
    _note(user, "session_reminder", seen - datetime.timedelta(days=4))
    return user, seen


def _rows(content):
    """Each rendered notification row's <li>…</li>, in page order."""
    return re.findall(r'<li class="cc-rd-nrow[^"]*">.*?</li>', content, flags=re.S)


def _resource(name="Quiet floor"):
    return Resource.objects.create(name=name, latitude=Decimal("35.3"), longitude=Decimal("-80.7"))


def _tip(resource, *, at=None, text="Couches free", author=None):
    tip = Tip.objects.create(
        user=author or User.objects.create_user(username=f"author{Tip.objects.count()}"),
        tip_type=Tip.TipType.RECOMMENDATION,
        text=text,
        resource=resource,
    )
    if at is not None:
        Tip.objects.filter(pk=tip.pk).update(created_at=at)
    return tip


@pytest.mark.django_db
def test_rail_counts_and_unread_tint_follow_the_previous_seen_at(client):
    user, _seen = _scenario()
    client.force_login(user)
    content = client.get(reverse("notifications")).content.decode()

    assert re.search(r">All<em>3 new</em></a>", content)
    assert re.search(r"Events<em>2</em></a>", content)
    assert re.search(r"Clubs<em>1</em></a>", content)
    assert re.search(r"Study groups<em>0</em></a>", content)

    rows = _rows(content)
    assert len(rows) == 5
    for row in rows[:3]:
        assert "cc-rd-unread" in row
        # The dot is the row's last element.
        assert re.search(r'<span class="cc-rd-dot" aria-hidden="true"></span>\s*</li>$', row)
        assert '<span class="cc-visually-hidden">Unread: </span>' in row
    for row in rows[3:]:
        assert "cc-rd-unread" not in row
        assert "cc-rd-dot" not in row


@pytest.mark.django_db
def test_get_still_clears_the_bell_and_since_keeps_the_tint(client):
    user, seen = _scenario()
    client.force_login(user)
    before = timezone.now()
    client.get(reverse("notifications"))

    state = NotificationState.objects.get(user=user)
    assert state.notifications_seen_at >= before
    assert unread_updates_count(user) == 0

    query = urlencode({"kind": "all", "since": seen.isoformat()})
    again = client.get(f"{reverse('notifications')}?{query}").content.decode()
    assert sum("cc-rd-unread" in row for row in _rows(again)) == 3
    # Without since, the reset seen-at applies and nothing is tinted.
    plain = client.get(reverse("notifications")).content.decode()
    assert "cc-rd-unread" not in plain


@pytest.mark.django_db
def test_rail_links_carry_since(client):
    user, seen = _scenario()
    client.force_login(user)
    content = client.get(reverse("notifications")).content.decode()
    since = urlencode({"since": seen.isoformat()})
    assert f'href="?kind=events&amp;{since}"' in content


@pytest.mark.django_db
def test_kind_filters_list_only_their_types(client):
    user, _seen = _scenario()
    _note(user, "report", timezone.now() - datetime.timedelta(days=2), message="report row")
    client.force_login(user)

    def messages(kind):
        response = client.get(reverse("notifications"), {"kind": kind})
        return {row["notification"].type for row in response.context["rows"]}

    assert messages("events") == {"waitlist", "event_cancelled"}
    assert messages("clubs") == {"president_nominated", "club_approved"}
    assert messages("study") == {"session_reminder"}
    assert "report" in messages("all")
    assert messages("nonsense") == messages("all")
    nonsense = client.get(reverse("notifications"), {"kind": "nonsense"})
    assert nonsense.context["kind"] == "all"


def test_kind_of_is_case_insensitive_and_unknown_types_are_all_only():
    assert kind_of("Waitlist") == "events"
    assert kind_of(" CLUB ") == "clubs"
    assert kind_of("friend") == "study"
    assert kind_of("report") is None


@pytest.mark.django_db
def test_future_or_garbage_since_is_ignored(client):
    user, seen = _scenario()
    client.force_login(user)
    future = (timezone.now() + datetime.timedelta(days=1)).isoformat()
    for value in (future, "not-a-date", "2026-10-01T10:00:00"):
        # Re-seat seen-at each time: every GET resets it.
        NotificationState.objects.filter(user=user).update(notifications_seen_at=seen)
        response = client.get(reverse("notifications"), {"since": value})
        tinted = [row for row in response.context["rows"] if row["unread"]]
        assert len(tinted) == 3, value


@pytest.mark.django_db
def test_tips_on_saved_places_count_in_the_rail_never_on_the_bell(client):
    user, seen = _scenario()
    saved = _resource("Saved lounge")
    unsaved = _resource("Unsaved lounge")
    Favorite.objects.create(user=user, target_type="resource", target_id=saved.pk)
    _tip(saved, text="Saved place tip")
    _tip(unsaved, text="Unsaved place tip")
    expired = _tip(saved, text="Expired tip text")
    Tip.objects.filter(pk=expired.pk).update(
        expires_at=timezone.now() - datetime.timedelta(minutes=1)
    )
    client.force_login(user)

    content = client.get(reverse("notifications")).content.decode()
    assert re.search(r"Tips<em>1</em></a>", content)
    assert "Saved place tip" in content  # the aside preview
    assert "Unsaved place tip" not in content
    assert "Expired tip text" not in content
    # The bell counts Updates only.
    assert unread_counts(user, seen)["all"] == 3
    assert unread_updates_count(user) == 0
    assert "cc-bell-badge" not in client.get(reverse("map")).content.decode()


@pytest.mark.django_db
def test_tips_kind_lists_saved_place_tips_newest_first_paged_without_authors(client):
    user = _user()
    resource = _resource("Library 3rd floor")
    Favorite.objects.create(user=user, target_type="resource", target_id=resource.pk)
    authors = [User.objects.create_user(username=f"secret_author_{i}") for i in range(3)]
    now = timezone.now()
    for i in range(21):
        _tip(
            resource,
            text=f"tip number {i:02d}",
            author=authors[i % 3],
            at=now - datetime.timedelta(minutes=i),
        )
    client.force_login(user)

    first = client.get(reverse("notifications"), {"kind": "tips"})
    body = first.content.decode()
    texts = [row["tip"].text for row in first.context["rows"]]
    assert texts == [f"tip number {i:02d}" for i in range(20)]
    assert "Load older" in body
    assert f'href="/resources/{resource.pk}/"><strong>Library 3rd floor</strong></a>' in body
    assert "secret_author" not in body
    assert "data-tips-aside" not in body

    second = client.get(
        reverse("notifications"), {"kind": "tips", "before": first.context["next_before"]}
    )
    assert [row["tip"].text for row in second.context["rows"]] == ["tip number 20"]
    assert "That's everything." in second.content.decode()


@pytest.mark.django_db
def test_tips_kind_with_no_tips_points_to_saved(client):
    client.force_login(_user())
    content = client.get(reverse("notifications"), {"kind": "tips"}).content.decode()
    assert "No active tips on your saved places." in content
    assert 'href="/saved/"' in content


@pytest.mark.django_db
def test_aside_with_no_saved_places_asks_to_save_some(client):
    client.force_login(_user())
    content = client.get(reverse("notifications")).content.decode()
    assert "Tips near your places" in content
    assert "Save places to see their tips here." in content


@pytest.mark.django_db
def test_mark_all_as_read_sets_seen_at_and_returns_to_the_kind(client):
    user, _seen = _scenario()
    client.force_login(user)
    before = timezone.now()
    response = client.post(reverse("notifications_mark_read"), {"kind": "clubs"})
    assert response.status_code == 302
    assert response.url == "/notifications/?kind=clubs"
    assert NotificationState.objects.get(user=user).notifications_seen_at >= before
    page = client.get(response.url).content.decode()
    assert "cc-rd-unread" not in page
    assert "Mark all as read</button>" in page and "disabled>Mark all as read" in page

    bogus = client.post(reverse("notifications_mark_read"), {"kind": "<script>"})
    assert bogus.url == "/notifications/?kind=all"


@pytest.mark.django_db
def test_mark_all_as_read_is_post_only_and_signed_in_only(client):
    anonymous = client.post(reverse("notifications_mark_read"))
    assert anonymous.status_code == 302
    assert anonymous.url.startswith("/accounts/login/")
    client.force_login(_user())
    assert client.get(reverse("notifications_mark_read")).status_code == 405


@pytest.mark.django_db
def test_today_and_earlier_split_at_local_midnight(client):
    user = _user()
    midnight = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    _note(user, "club", midnight + datetime.timedelta(minutes=1), message="just after midnight")
    _note(user, "club", midnight - datetime.timedelta(minutes=1), message="late yesterday")
    client.force_login(user)
    response = client.get(reverse("notifications"))
    assert [r["notification"].message for r in response.context["today_rows"]] == [
        "just after midnight"
    ]
    assert [r["notification"].message for r in response.context["earlier_rows"]] == [
        "late yesterday"
    ]
    content = response.content.decode()
    assert content.index(">Today</h2>") < content.index("just after midnight")
    assert content.index(">Earlier</h2>") < content.index("late yesterday")


@pytest.mark.django_db
def test_unsafe_links_still_render_without_a_link(client):
    user = _user()
    _note(user, "club", timezone.now(), message="js link", link_url="javascript:alert(1)")
    _note(user, "club", timezone.now(), message="relative", link_url="//evil.example")
    _note(user, "club", timezone.now(), message="good", link_url="/clubs/3/")
    client.force_login(user)
    content = client.get(reverse("notifications")).content.decode()
    assert "javascript:alert(1)" not in content
    assert "//evil.example" not in content
    assert 'href="/clubs/3/">View club</a>' in content


@pytest.mark.django_db
def test_empty_and_last_page_copy_is_unchanged(client):
    user = _user()
    client.force_login(user)
    assert "Nothing here yet." in client.get(reverse("notifications")).content.decode()
    _note(user, "club", timezone.now())
    assert "That's everything." in client.get(reverse("notifications")).content.decode()


@pytest.mark.django_db
def test_notifications_page_loads_redesign_css_and_has_a_building_free_rail(client):
    client.force_login(_user())
    content = client.get(reverse("notifications")).content.decode()
    assert "css/redesign.css" in content.split("</head>")[0]
    assert '<nav class="cc-rd-rail-links" aria-label="Notification types">' in content
    assert "Tips never count toward the bell." in content


@pytest.mark.django_db
def test_a_building_tip_on_a_saved_building_is_listed(client):
    user = _user()
    building = Building.objects.create(
        name="Atkins",
        campus_number="4",
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
        building_type="academic",
    )
    Favorite.objects.create(user=user, target_type="building", target_id=building.pk)
    Tip.objects.create(
        user=_user("other19"), tip_type=Tip.TipType.HEADS_UP, text="Side door", building=building
    )
    client.force_login(user)
    content = client.get(reverse("notifications"), {"kind": "tips"}).content.decode()
    assert f'href="/buildings/{building.pk}/"><strong>Atkins</strong></a>' in content

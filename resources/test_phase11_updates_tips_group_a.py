"""Group A, Phase 11 tasks 7-9 (docs/pipeline/group-a/09-phase11-13-group-a-plan.md):
Updates versus tips, the tips feed and its HTTP endpoint. Its own file so it
does not conflict with the other Phase 11 test files."""

import itertools
import json
from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from resources.models import (
    Building,
    Notification,
    NotificationState,
    Resource,
    Tip,
    TipVote,
)
from resources.notifications import notify, unread_updates_count, updates_for
from resources.tips import TIPS_FEED_MAX_LIMIT, tips_feed

User = get_user_model()
_counter = itertools.count(1)


def make_user(prefix="student"):
    return User.objects.create_user(username=f"{prefix}-{next(_counter)}")


def make_note(user, type, minutes_ago, message=None):
    note = Notification.objects.create(user=user, type=type, message=message or f"{type} message")
    Notification.objects.filter(pk=note.pk).update(
        created_at=timezone.now() - timedelta(minutes=minutes_ago)
    )
    note.refresh_from_db()
    return note


# --- T7 Updates --------------------------------------------------------------


@pytest.mark.django_db
def test_updates_for_excludes_tip_rows_and_deletes_nothing():
    user = make_user()
    oldest = make_note(user, "waitlist", 30)
    middle = make_note(user, "event_cancelled", 20)
    newest = make_note(user, "club_approved", 10)
    make_note(user, "tip", 5, "Your tip on Belk Plaza was added.")
    make_note(user, "tip", 1, "Another tip.")
    assert list(updates_for(user)) == [newest, middle, oldest]
    assert Notification.objects.filter(user=user).count() == 5


@pytest.mark.django_db
def test_updates_for_is_scoped_to_the_user():
    mine, theirs = make_user(), make_user()
    make_note(theirs, "waitlist", 5)
    assert list(updates_for(mine)) == []


@pytest.mark.django_db
def test_unread_updates_count_follows_the_single_seen_timestamp():
    user = make_user()
    make_note(user, "waitlist", 30)
    make_note(user, "event_cancelled", 20)
    newest = make_note(user, "club_approved", 10)
    make_note(user, "tip", 5)
    assert unread_updates_count(user) == 3  # no state row yet
    NotificationState.objects.create(
        user=user, notifications_seen_at=newest.created_at + timedelta(seconds=1)
    )
    assert unread_updates_count(user) == 0
    make_note(user, "tip", 0)  # a tip created later does not raise it
    assert unread_updates_count(user) == 0
    make_note(user, "waitlist", 0)
    assert unread_updates_count(user) == 1


@pytest.mark.django_db
def test_unread_updates_count_for_anonymous_is_zero():
    assert unread_updates_count(AnonymousUser()) == 0
    assert list(updates_for(AnonymousUser())) == []


@pytest.mark.django_db
def test_notify_refuses_the_tip_type_and_writes_no_row():
    user = make_user()
    with pytest.raises(ValueError, match="tips feed"):
        notify(user=user, type="tip", message="x")
    assert Notification.objects.count() == 0
    assert notify(user=user, type="waitlist", message="ok").pk


def test_there_is_exactly_one_read_state_field():
    seen_fields = [
        f"{model.__name__}.{field.name}"
        for model in (Notification, NotificationState)
        for field in model._meta.get_fields()
        if field.name.endswith("_seen_at")
    ]
    assert seen_fields == ["NotificationState.notifications_seen_at"]


@pytest.mark.django_db
@pytest.mark.skip(
    reason="Pending Group B: student_views.notifications_view must call updates_for "
    "(the wiring edit is deferred while group-b/phase10-tips-ui rewrites that file)."
)
def test_notifications_view_lists_only_updates_and_still_resets_seen_at(client):
    user = make_user()
    for kind in ("waitlist", "event_cancelled", "club_approved"):
        make_note(user, kind, 10)
    make_note(user, "tip", 5, "A TIP MESSAGE")
    client.force_login(user)
    response = client.get(reverse("notifications"))
    body = response.content.decode()
    assert "A TIP MESSAGE" not in body
    assert body.count("waitlist message") == 1
    assert NotificationState.objects.get(user=user).notifications_seen_at is not None


# --- T8 tips_feed ------------------------------------------------------------


@pytest.fixture
def place(db):
    building = Building.objects.create(
        name="Atkins",
        campus_number="0004",
        latitude=Decimal("35.305808"),
        longitude=Decimal("-80.732184"),
        building_type="academic",
    )
    resource = Resource.objects.create(
        name="Quiet Floor",
        building=building,
        latitude=Decimal("35.3059"),
        longitude=Decimal("-80.7321"),
    )
    return building, resource


def make_tip(resource, *, minutes_ago=0, tip_type="issue", **overrides):
    fields = {
        "user": make_user("author"),
        "tip_type": tip_type,
        "resource": resource,
        "text": f"tip {next(_counter)}",
    }
    if tip_type == "availability":
        fields.setdefault("availability_signal", "empty")
    fields.update(overrides)
    tip = Tip.objects.create(**fields)
    Tip.objects.filter(pk=tip.pk).update(created_at=timezone.now() - timedelta(minutes=minutes_ago))
    tip.refresh_from_db()
    return tip


def test_feed_returns_only_active_unexpired_tips_newest_first(place):
    _building, resource = place
    older = make_tip(resource, minutes_ago=20)
    newer = make_tip(resource, minutes_ago=10)
    make_tip(resource, minutes_ago=15, status=Tip.Status.RESOLVED)
    make_tip(resource, minutes_ago=15, expires_at=timezone.now() - timedelta(minutes=1))
    feed = tips_feed()
    assert [item["id"] for item in feed["items"]] == [newer.id, older.id]
    assert feed["has_more"] is False and feed["next_before"] is None


def test_feed_item_shape_and_nulls(place):
    building, resource = place
    tip = make_tip(resource, tip_type="availability", expires_at=None, floor_room="2nd floor")
    item = tips_feed()["items"][0]
    assert item["id"] == tip.id
    assert item["tip_type_label"] == "Availability"
    assert item["availability_signal"] == "empty"
    assert item["resource"] == {"id": resource.id, "name": "Quiet Floor"}
    assert item["building"] is None  # the tip itself has no building
    assert item["expires_at"] is None
    assert item["author"] is None
    assert item["my_vote"] is None
    assert (item["confirm_count"], item["resolved_count"]) == (0, 0)
    building_tip = make_tip(None, building=building, tip_type="heads_up")
    assert tips_feed(tip_types=["heads_up"])["items"][0]["building"] == {
        "id": building.id,
        "name": "Atkins",
    }
    assert building_tip.id


def test_feed_filters_by_type_building_and_resource_and_rejects_unknown_type(place):
    building, resource = place
    issue = make_tip(resource, tip_type="issue")
    make_tip(resource, tip_type="heads_up")
    assert [i["id"] for i in tips_feed(tip_types=["issue"])["items"]] == [issue.id]
    assert len(tips_feed(building_id=building.id)["items"]) == 0  # tips carry no building
    assert len(tips_feed(resource_id=resource.id)["items"]) == 2
    with pytest.raises(ValidationError) as error:
        tips_feed(tip_types=["bogus"])
    assert "issue" in str(error.value)


def test_feed_paginates_without_overlap_or_gap(place):
    _building, resource = place
    made = [make_tip(resource, minutes_ago=index) for index in range(45)]
    expected = [tip.id for tip in sorted(made, key=lambda t: (-t.created_at.timestamp(), -t.id))]
    first = tips_feed(limit=20)
    assert len(first["items"]) == 20 and first["has_more"] is True
    second = tips_feed(limit=20, before=first["next_before"])
    assert len(second["items"]) == 20 and second["has_more"] is True
    third = tips_feed(limit=20, before=second["next_before"])
    assert len(third["items"]) == 5 and third["has_more"] is False
    assert third["next_before"] is None
    seen = [i["id"] for page in (first, second, third) for i in page["items"]]
    assert seen == expected


def test_feed_query_count_is_constant(place, django_assert_max_num_queries):
    _building, resource = place
    voter = make_user("voter")
    for index in range(30):
        tip = make_tip(resource, minutes_ago=index)
        TipVote.objects.create(user=voter, tip=tip, kind="confirm")
    with django_assert_max_num_queries(4):
        feed = tips_feed(viewer=voter, limit=20)
    assert len(feed["items"]) == 20
    assert all(item["my_vote"] == "confirm" for item in feed["items"])


def test_feed_counts_votes_and_reports_my_vote(place):
    _building, resource = place
    tip = make_tip(resource)
    voters = [make_user("voter") for _ in range(3)]
    TipVote.objects.create(user=voters[0], tip=tip, kind="confirm")
    TipVote.objects.create(user=voters[1], tip=tip, kind="confirm")
    TipVote.objects.create(user=voters[2], tip=tip, kind="resolved")
    item = tips_feed(viewer=voters[2])["items"][0]
    assert (item["confirm_count"], item["resolved_count"], item["my_vote"]) == (2, 1, "resolved")
    assert tips_feed()["items"][0]["my_vote"] is None


def test_feed_never_includes_notifications_or_identity(place):
    _building, resource = place
    author = User.objects.create_user(username="real-author", email="author@uncc.example")
    make_tip(resource, user=author)
    for _ in range(5):
        make_note(author, "tip", 1)
    feed = tips_feed()
    assert len(feed["items"]) == 1
    flattened = json.dumps(feed)
    assert "email" not in flattened
    assert "author@uncc.example" not in flattened and "real-author" not in flattened


def test_feed_rejects_bad_limit_and_cursor(place):
    _building, resource = place
    make_tip(resource)
    with pytest.raises(ValidationError):
        tips_feed(limit=0)
    with pytest.raises(ValidationError):
        tips_feed(before=999999)
    assert len(tips_feed(limit=10_000)["items"]) == 1
    assert TIPS_FEED_MAX_LIMIT == 50


# --- T9 HTTP endpoint --------------------------------------------------------


def test_feed_endpoint_clamps_limit_and_serves_anonymous(place, client):
    _building, resource = place
    for index in range(60):
        make_tip(resource, minutes_ago=index)
    response = client.get(reverse("tips_feed"), {"limit": "1000"})
    assert response.status_code == 200
    body = response.json()
    assert len(body["items"]) == 50
    assert all(item["my_vote"] is None for item in body["items"])
    assert body["has_more"] is True and body["as_of"]


@pytest.mark.parametrize(
    "params",
    [{"limit": "abc"}, {"before": "abc"}, {"type": "bogus"}, {"building": "x"}, {"limit": "0"}],
)
def test_feed_endpoint_bad_input_is_a_plain_400(place, client, params):
    response = client.get(reverse("tips_feed"), params)
    assert response.status_code == 400
    assert response.json()["error"]


def test_feed_endpoint_my_vote_and_type_filter(place, client):
    _building, resource = place
    voter = make_user("voter")
    voted = make_tip(resource, tip_type="issue")
    make_tip(resource, tip_type="heads_up")
    TipVote.objects.create(user=voter, tip=voted, kind="confirm")
    client.force_login(voter)
    response = client.get(reverse("tips_feed"), {"type": ["issue", "accessibility"]})
    items = response.json()["items"]
    assert [item["id"] for item in items] == [voted.id]
    assert items[0]["my_vote"] == "confirm"


def test_feed_endpoint_rejects_post(client):
    assert client.post(reverse("tips_feed")).status_code == 405


def test_feed_empty_state_is_200_with_no_items(db, client):
    response = client.get(reverse("tips_feed"))
    assert response.status_code == 200
    assert response.json()["items"] == []


# --- Tester round 1: tip type normalisation ------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize("kind", ["Tip", "TIP", " tip", "tip ", "\ttip\n"])
def test_notify_refuses_case_and_whitespace_variants_of_tip(kind):
    user = make_user()
    with pytest.raises(ValueError):
        notify(user=user, type=kind, message="x")
    assert Notification.objects.count() == 0


@pytest.mark.django_db
def test_updates_exclude_case_variants_of_tip_written_around_notify():
    user = make_user()
    keep = make_note(user, "waitlist", 10)
    make_note(user, "Tip", 5)
    make_note(user, "TIP", 4)
    assert list(updates_for(user)) == [keep]
    assert unread_updates_count(user) == 1

"""Phase 14b (Group A): friends-only visibility, check-in names, host invite.

Blocked on Group D's Friendship until this branch. See
docs/pipeline/group-a/07-phase14-group-a-plan.md section 3 (Phase 14b).
Near Me's friend-registered bonus (task 10) is included now that Friendship exists.
"""

import itertools
from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from resources.events import (
    ALREADY_INVITED,
    CANNOT_MANAGE_EVENT,
    FRIENDS_ONLY_SESSION,
    INVITE_NOT_A_FRIEND,
    NO_PENDING_INVITE,
    accept_session_invite,
    decline_session_invite,
    invite_to_session,
    register_for_event,
    study_sessions_for,
    studying_friends_at_building,
    visible_checked_in_attendees,
    visible_events_for,
)
from resources.friends import accept_friendship, request_friendship
from resources.models import Building, Event, EventRegistration, Friendship, Notification, Resource

User = get_user_model()
_host_counter = itertools.count(1)


def _user(username="student"):
    return User.objects.create_user(username=username)


def _building(name="Atkins"):
    return Building.objects.create(
        name=name,
        campus_number="0004",
        latitude=Decimal("35.305808"),
        longitude=Decimal("-80.732184"),
        building_type="academic",
    )


def _session(host=None, *, hours_from_now=24, duration_hours=1, **overrides):
    host = host or _user(f"host-{next(_host_counter)}")
    now = timezone.now()
    fields = {
        "club": None,
        "created_by": host,
        "title": "Study session",
        "event_type": Event.EventType.STUDY_GROUP,
        "start_time": now + timedelta(hours=hours_from_now),
        "end_time": now + timedelta(hours=hours_from_now + duration_hours),
        "waitlist_cap": 10,
    }
    fields.update(overrides)
    return Event.objects.create(**fields)


def _be_friends(a, b):
    request_friendship(requester=a, addressee=b)
    accept_friendship(actor=b, other=a)


@pytest.mark.django_db
def test_a_friend_can_see_a_friends_only_session_and_a_stranger_cannot():
    host = _user("host")
    friend = _user("friend")
    stranger = _user("stranger")
    _be_friends(host, friend)
    session = _session(host=host, visibility=Event.Visibility.FRIENDS_ONLY)

    assert session in visible_events_for(host)
    assert session in visible_events_for(friend)
    assert session not in visible_events_for(stranger)
    assert session not in visible_events_for(None)


@pytest.mark.django_db
def test_a_friend_can_register_for_a_friends_only_session():
    host = _user("host")
    friend = _user("friend")
    _be_friends(host, friend)
    session = _session(host=host, visibility=Event.Visibility.FRIENDS_ONLY)

    registration = register_for_event(user=friend, event=session)

    assert registration.status == EventRegistration.Status.REGISTERED


@pytest.mark.django_db
def test_a_stranger_still_cannot_register_for_a_friends_only_session():
    host = _user("host")
    stranger = _user("stranger")
    session = _session(host=host, visibility=Event.Visibility.FRIENDS_ONLY)

    with pytest.raises(ValidationError, match=FRIENDS_ONLY_SESSION):
        register_for_event(user=stranger, event=session)


@pytest.mark.django_db
def test_study_sessions_for_includes_friends_only_sessions_for_a_friend():
    host = _user("host")
    friend = _user("friend")
    _be_friends(host, friend)
    _session(host=host, title="Friends calc", visibility=Event.Visibility.FRIENDS_ONLY)

    titles = {s.title for s in study_sessions_for(friend)}
    assert "Friends calc" in titles
    assert "Friends calc" not in {s.title for s in study_sessions_for(_user("stranger"))}


@pytest.mark.django_db
def test_checked_in_names_are_hidden_until_the_viewer_registers():
    host = _user("host")
    friend = _user("friend")
    stranger = _user("stranger")
    _be_friends(host, friend)
    session = _session(host=host, visibility=Event.Visibility.OPEN)
    register_for_event(user=host, event=session)
    register_for_event(user=friend, event=session)
    register_for_event(user=stranger, event=session)

    assert list(visible_checked_in_attendees(_user("not-in"), session)) == []
    assert list(visible_checked_in_attendees(None, session)) == []

    names = [r.user.username for r in visible_checked_in_attendees(friend, session)]
    assert set(names) == {"host", "friend"}
    assert "stranger" not in names


@pytest.mark.django_db
def test_studying_friends_at_building_names_friends_checked_in_now():
    host = _user("host")
    friend = _user("friend")
    other = _user("other")
    _be_friends(host, friend)
    building = _building()
    now_session = _session(
        host=host,
        hours_from_now=-1,
        duration_hours=3,
        building=building,
        title="Now",
    )
    later = _session(
        host=host,
        hours_from_now=4,
        duration_hours=1,
        building=building,
        title="Later",
    )
    register_for_event(user=friend, event=now_session)
    register_for_event(user=other, event=now_session)
    register_for_event(user=friend, event=later)

    names = [r.user.username for r in studying_friends_at_building(host, building)]
    assert names == ["friend"]


@pytest.mark.django_db
def test_host_can_invite_a_friend_who_is_notified():
    host = _user("host")
    friend = _user("friend")
    _be_friends(host, friend)
    session = _session(host=host, title="Invite me")

    row = invite_to_session(actor=host, event=session, user=friend)

    assert row.status == EventRegistration.Status.INVITED
    note = Notification.objects.get(user=friend, type="session_invite")
    assert "Invite me" in note.message


@pytest.mark.django_db
def test_host_cannot_invite_a_stranger_or_a_non_host_cannot_invite():
    host = _user("host")
    stranger = _user("stranger")
    session = _session(host=host)

    with pytest.raises(ValidationError, match=INVITE_NOT_A_FRIEND):
        invite_to_session(actor=host, event=session, user=stranger)
    with pytest.raises(ValidationError, match=CANNOT_MANAGE_EVENT):
        invite_to_session(actor=stranger, event=session, user=host)


@pytest.mark.django_db
def test_accepting_an_invite_registers_and_declining_cancels():
    host = _user("host")
    friend = _user("friend")
    other = _user("other")
    _be_friends(host, friend)
    _be_friends(host, other)
    session = _session(host=host, visibility=Event.Visibility.FRIENDS_ONLY)
    invite_to_session(actor=host, event=session, user=friend)
    invite_to_session(actor=host, event=session, user=other)

    accepted = accept_session_invite(actor=friend, event=session)
    declined = decline_session_invite(actor=other, event=session)

    assert accepted.status == EventRegistration.Status.REGISTERED
    assert declined.status == EventRegistration.Status.CANCELLED
    with pytest.raises(ValidationError, match=NO_PENDING_INVITE):
        accept_session_invite(actor=other, event=session)
    with pytest.raises(ValidationError, match=ALREADY_INVITED):
        invite_to_session(actor=host, event=session, user=friend)


@pytest.mark.django_db
def test_friends_only_session_share_link_404s_for_a_stranger_and_opens_for_a_friend(client):
    host = _user("host")
    friend = _user("friend")
    stranger = _user("stranger")
    _be_friends(host, friend)
    session = _session(host=host, visibility=Event.Visibility.FRIENDS_ONLY)
    url = reverse("event_detail", args=[session.pk])

    client.force_login(stranger)
    assert client.get(url).status_code == 404
    client.force_login(friend)
    assert client.get(url).status_code == 200
    client.logout()
    # Hidden from anonymous the same way a pending club is — existence
    # does not leak as a login redirect.
    assert client.get(url).status_code == 404


@pytest.mark.django_db
def test_open_session_share_link_requires_sign_in(client):
    session = _session(visibility=Event.Visibility.OPEN)
    url = reverse("event_detail", args=[session.pk])

    response = client.get(url)
    assert response.status_code == 302
    assert response["Location"].startswith(reverse("login"))
    assert f"next={url}" in response["Location"]


# --- Near Me friend bonus (task 10) ------------------------------------------


@pytest.mark.django_db
def test_score_adds_the_friend_registered_bonus():
    from resources.ranking import FRIEND_REGISTERED_BONUS, score

    assert score(1, 0) == pytest.approx(30)
    assert score(1, 0, friend_registered=True) == pytest.approx(30 + FRIEND_REGISTERED_BONUS)


@pytest.mark.django_db
def test_near_me_boosts_a_resource_where_a_friend_registered_for_an_upcoming_session():
    from resources.ranking import FRIEND_REGISTERED_BONUS, rank_resources

    host = _user("host")
    friend = _user("friend")
    viewer = _user("viewer")
    stranger = _user("stranger")
    _be_friends(viewer, friend)
    building = _building()
    lounge = Resource.objects.create(
        name="Atkins lounge",
        building=building,
        latitude=Decimal("35.305808"),
        longitude=Decimal("-80.732184"),
    )
    session = _session(host=host, building=building, hours_from_now=2)
    register_for_event(user=friend, event=session)

    origin = (float(lounge.latitude), float(lounge.longitude))
    without = {r.resource.name: r.score for r in rank_resources(*origin)}
    with_friend = {
        r.resource.name: r.score for r in rank_resources(*origin, viewer=viewer)
    }
    as_stranger = {
        r.resource.name: r.score for r in rank_resources(*origin, viewer=stranger)
    }

    assert with_friend["Atkins lounge"] == pytest.approx(
        without["Atkins lounge"] + FRIEND_REGISTERED_BONUS
    )
    assert as_stranger["Atkins lounge"] == pytest.approx(without["Atkins lounge"])


@pytest.mark.django_db
def test_near_me_friend_bonus_ignores_a_session_that_has_already_ended():
    from resources.ranking import rank_resources

    host = _user("host")
    friend = _user("friend")
    viewer = _user("viewer")
    _be_friends(viewer, friend)
    building = _building()
    lounge = Resource.objects.create(
        name="Atkins lounge",
        building=building,
        latitude=Decimal("35.305808"),
        longitude=Decimal("-80.732184"),
    )
    past = _session(host=host, building=building, hours_from_now=-3, duration_hours=1)
    EventRegistration.objects.create(
        user=friend, event=past, status=EventRegistration.Status.REGISTERED
    )

    origin = (float(lounge.latitude), float(lounge.longitude))
    plain = {r.resource.name: r.score for r in rank_resources(*origin)}
    boosted = {r.resource.name: r.score for r in rank_resources(*origin, viewer=viewer)}
    assert boosted["Atkins lounge"] == pytest.approx(plain["Atkins lounge"])


@pytest.mark.django_db
def test_seed_demo_creates_friendships_and_club_less_sessions():
    from django.core.management import call_command

    call_command("seed_demo")

    assert Friendship.objects.filter(status=Friendship.Status.ACCEPTED).exists()
    assert Event.objects.filter(
        club__isnull=True, event_type=Event.EventType.STUDY_GROUP
    ).exists()

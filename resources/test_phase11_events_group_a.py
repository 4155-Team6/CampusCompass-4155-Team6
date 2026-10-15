"""Group A, Phase 11 tasks 3-6 (docs/pipeline/group-a/09-phase11-13-group-a-plan.md):
past events, the map's include_past, and Add to calendar (.ics and Google link).
Its own file so it does not conflict with test_phase11_group_a.py."""

import itertools
from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from resources.clubs import approve_club, register_club
from resources.events import past_events_for, upcoming_events_for
from resources.models import Building, ClubMembership, Event
from resources.views import map_payload

User = get_user_model()
_counter = itertools.count(1)


@pytest.fixture
def building(db):
    return Building.objects.create(
        name="Atkins",
        campus_number="0004",
        latitude=Decimal("35.305808"),
        longitude=Decimal("-80.732184"),
        building_type="academic",
    )


@pytest.fixture
def club(db):
    president = User.objects.create_user(username="pres")
    admin = User.objects.create_user(username="siteadmin")
    club = register_club(user=president, name="Chess Club")
    approve_club(club, approved_by=admin)
    return club


def make_event(club, *, building=None, ends_in_hours=-24, duration_hours=1, **overrides):
    end = timezone.now() + timedelta(hours=ends_in_hours)
    fields = {
        "club": club,
        "created_by": User.objects.create_user(username=f"creator-{next(_counter)}"),
        "title": "Event",
        "start_time": end - timedelta(hours=duration_hours),
        "end_time": end,
        "building": building,
    }
    fields.update(overrides)
    return Event.objects.create(**fields)


# --- T3 past_events_for / upcoming_events_for -----------------------------------


def test_past_event_is_past_not_upcoming_and_status_is_unchanged(club):
    event = make_event(club, ends_in_hours=-24)
    assert event in past_events_for(None)
    assert event not in upcoming_events_for(None)
    event.refresh_from_db()
    assert event.status == Event.Status.ACTIVE


def test_event_ending_exactly_now_is_upcoming_not_past(club):
    now = timezone.now()
    event = make_event(club, end_time=now, start_time=now - timedelta(hours=1))
    assert event in upcoming_events_for(None, now=now)
    assert event not in past_events_for(None, now=now)


def test_cancelled_past_event_needs_include_cancelled(club):
    event = make_event(club, status=Event.Status.CANCELLED)
    assert event not in past_events_for(None)
    assert event in past_events_for(None, include_cancelled=True)


def test_archived_past_event_is_past_and_archived_future_event_is_in_neither(club):
    ended = make_event(club, status=Event.Status.ARCHIVED, ends_in_hours=-24)
    future = make_event(club, status=Event.Status.ARCHIVED, ends_in_hours=24)
    assert ended in past_events_for(None)
    assert future not in past_events_for(None)
    assert future not in upcoming_events_for(None)
    assert ended not in upcoming_events_for(None)


def test_members_only_past_event_visible_to_active_member_only(club):
    event = make_event(club, members_only=True)
    outsider = User.objects.create_user(username="outsider")
    member = User.objects.create_user(username="member")
    ClubMembership.objects.create(user=member, club=club, status=ClubMembership.Status.ACTIVE)
    assert event not in past_events_for(outsider)
    assert event not in past_events_for(None)
    assert event in past_events_for(member)


def test_friends_only_past_session_visible_to_host_only(db):
    host = User.objects.create_user(username="host")
    other = User.objects.create_user(username="other")
    session = make_event(
        None,
        created_by=host,
        event_type=Event.EventType.STUDY_GROUP,
        visibility=Event.Visibility.FRIENDS_ONLY,
    )
    assert session in past_events_for(host)
    assert session not in past_events_for(other)
    assert session not in past_events_for(None)


# --- T4 map_payload include_past --------------------------------------------------


def test_map_payload_default_has_no_past_events_and_new_keys(club, building):
    make_event(club, building=building, ends_in_hours=-24)
    upcoming = make_event(club, building=building, ends_in_hours=48, title="Soon")
    payload = map_payload()
    assert payload["include_past"] is False
    assert [e["id"] for e in payload["events"]] == [upcoming.id]
    entry = payload["events"][0]
    assert set(entry) == {
        "id",
        "title",
        "club_name",
        "building_id",
        "start_time",
        "end_time",
        "is_past",
        "detail_url",
    }
    assert entry["is_past"] is False
    assert entry["end_time"] == upcoming.end_time.isoformat()


def test_map_payload_include_past_window_cancelled_and_ordering(club, building):
    three_days = make_event(club, building=building, ends_in_hours=-72, title="three days")
    one_day = make_event(club, building=building, ends_in_hours=-24, title="one day")
    make_event(club, building=building, ends_in_hours=-24 * 8, title="eight days")
    make_event(
        club, building=building, ends_in_hours=-24, title="cancelled", status=Event.Status.CANCELLED
    )
    make_event(club, building=None, ends_in_hours=-24, title="no building")
    soon = make_event(club, building=building, ends_in_hours=48, title="soon")
    payload = map_payload(include_past=True)
    assert payload["include_past"] is True
    assert [e["id"] for e in payload["events"]] == [soon.id, one_day.id, three_days.id]
    assert [e["is_past"] for e in payload["events"]] == [False, True, True]


def test_map_payload_include_past_respects_viewer_visibility(club, building):
    hidden = make_event(club, building=building, ends_in_hours=-24, members_only=True)
    assert hidden.id not in [e["id"] for e in map_payload(viewer=None, include_past=True)["events"]]
    member = User.objects.create_user(username="member")
    ClubMembership.objects.create(user=member, club=club, status=ClubMembership.Status.ACTIVE)
    assert hidden.id in [e["id"] for e in map_payload(viewer=member, include_past=True)["events"]]

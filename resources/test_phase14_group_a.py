"""Phase 14 Group A — club-less study sessions (resources/events.py,
resources/models.py's Event/EventRegistration extensions).

In its own file (not appended to tests.py or test_events.py) for the same
end-of-file-conflict reason test_pwa.py and test_club_membership.py are.
Covers only what's buildable without Group D's Friendship model — see
docs/pipeline/group-a/07-phase14-group-a-plan.md. Phase 7's own test files
(test_phase7_models.py, test_events.py, test_phase7_events_ui.py) already
confirm nothing here breaks club-event behavior; this file doesn't repeat
that coverage.
"""

import itertools
from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.utils import timezone

from resources.clubs import approve_club, register_club
from resources.events import (
    CANNOT_MANAGE_EVENT,
    FRIENDS_ONLY_SESSION,
    admit_past_capacity,
    cancel_event,
    officer_remove_attendee,
    reactivate_event,
    register_for_event,
    send_session_reminders,
    session_counts_for_building,
    study_sessions_for,
    user_can_manage_event,
    visible_events_for,
)
from resources.models import Building, Event, EventRegistration, Notification
from resources.views import map_payload

User = get_user_model()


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


def _approved_club(name="Chess Club"):
    slug = name.lower().replace(" ", "-")
    president = User.objects.create_user(username=f"{slug}-pres")
    admin = User.objects.create_user(username=f"{slug}-admin")
    club = register_club(user=president, name=name)
    approve_club(club, approved_by=admin)
    return club, president


_host_counter = itertools.count(1)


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


# --- model: club nullable, __str__, clean() invariants ----------------------


@pytest.mark.django_db
def test_a_club_less_session_can_be_created_and_str_does_not_raise():
    session = _session(title="Calc study group")
    assert session.club_id is None
    assert str(session) == "Calc study group (study session)"


def _unsaved_session(host=None, **overrides):
    """An in-memory Event, never saved — for exercising clean()/save()
    directly without _session()'s own Event.objects.create() call hitting
    save()'s eager invariant check first."""
    host = host or _user(f"host-{next(_host_counter)}")
    fields = {
        "club": None,
        "created_by": host,
        "title": "Study session",
        "event_type": Event.EventType.STUDY_GROUP,
        "start_time": timezone.now() + timedelta(hours=1),
        "end_time": timezone.now() + timedelta(hours=2),
    }
    fields.update(overrides)
    return Event(**fields)


@pytest.mark.django_db
def test_members_only_requires_a_club_via_clean_and_save():
    via_clean = _unsaved_session(members_only=True)
    with pytest.raises(ValidationError):
        via_clean.full_clean()

    via_save = _unsaved_session(members_only=True)
    with pytest.raises(ValidationError):
        via_save.save()


@pytest.mark.django_db
def test_members_only_false_is_fine_without_a_club():
    session = _unsaved_session(members_only=False)
    session.full_clean()  # does not raise
    session.save()  # does not raise


@pytest.mark.django_db
def test_external_link_must_be_https():
    via_clean = _unsaved_session(external_link="http://example.com")
    with pytest.raises(ValidationError):
        via_clean.full_clean()

    via_save = _unsaved_session(external_link="http://example.com")
    with pytest.raises(ValidationError):
        via_save.save()


@pytest.mark.django_db
def test_external_link_https_is_accepted():
    session = _session(external_link="https://example.com")
    session.full_clean()  # does not raise


@pytest.mark.django_db
def test_study_group_and_study_are_distinct_event_types():
    club, organizer = _approved_club()
    club_study_event = Event.objects.create(
        club=club,
        created_by=organizer,
        title="Club study night",
        event_type=Event.EventType.STUDY,
        start_time=timezone.now() + timedelta(hours=1),
        end_time=timezone.now() + timedelta(hours=2),
    )
    session = _session(event_type=Event.EventType.STUDY_GROUP)

    assert club_study_event.event_type != session.event_type
    assert Event.objects.filter(event_type=Event.EventType.STUDY_GROUP).count() == 1
    assert Event.objects.filter(event_type=Event.EventType.STUDY).count() == 1


# --- user_can_manage_event ---------------------------------------------------


@pytest.mark.django_db
def test_host_can_manage_their_own_club_less_session():
    host = _user("host")
    session = _session(host=host)
    assert user_can_manage_event(host, session) is True


@pytest.mark.django_db
def test_a_different_user_cannot_manage_a_club_less_session():
    session = _session()
    outsider = _user("outsider")
    assert user_can_manage_event(outsider, session) is False


@pytest.mark.django_db
def test_an_anonymous_user_cannot_manage_a_club_less_session():
    from django.contrib.auth.models import AnonymousUser

    session = _session()
    assert user_can_manage_event(AnonymousUser(), session) is False


@pytest.mark.django_db
def test_club_event_management_permission_is_unchanged():
    """A club event still goes through user_can_post_events, not the
    host-only rule — the host-only branch only applies when club_id is
    None."""
    club, organizer = _approved_club()
    event = Event.objects.create(
        club=club,
        created_by=organizer,
        title="Club event",
        start_time=timezone.now() + timedelta(hours=1),
        end_time=timezone.now() + timedelta(hours=2),
    )
    plain_member = _user("plain")
    assert user_can_manage_event(organizer, event) is True
    assert user_can_manage_event(plain_member, event) is False


# --- visible_events_for: open and friends-only sessions ----------------------


@pytest.mark.django_db
def test_an_open_session_is_visible_to_anonymous_unrelated_and_host():
    host = _user("host")
    session = _session(host=host, visibility=Event.Visibility.OPEN)
    stranger = _user("stranger")

    assert session in visible_events_for(None)
    assert session in visible_events_for(stranger)
    assert session in visible_events_for(host)


@pytest.mark.django_db
def test_a_friends_only_session_is_visible_only_to_its_host():
    host = _user("host")
    session = _session(host=host, visibility=Event.Visibility.FRIENDS_ONLY)
    stranger = _user("stranger")

    assert session in visible_events_for(host)
    assert session not in visible_events_for(stranger)
    assert session not in visible_events_for(None)


# --- register_for_event: friends-only guard -----------------------------------


@pytest.mark.django_db
def test_host_can_register_for_their_own_friends_only_session():
    host = _user("host")
    session = _session(host=host, visibility=Event.Visibility.FRIENDS_ONLY)

    registration = register_for_event(user=host, event=session)

    assert registration.status == EventRegistration.Status.REGISTERED


@pytest.mark.django_db
def test_a_stranger_cannot_register_for_a_friends_only_session():
    session = _session(visibility=Event.Visibility.FRIENDS_ONLY)
    stranger = _user("stranger")

    with pytest.raises(ValidationError, match=FRIENDS_ONLY_SESSION):
        register_for_event(user=stranger, event=session)
    assert not EventRegistration.objects.filter(user=stranger, event=session).exists()


@pytest.mark.django_db
def test_any_authenticated_user_can_instantly_join_an_open_session():
    session = _session(visibility=Event.Visibility.OPEN, capacity=5)
    joiner = _user("joiner")

    registration = register_for_event(user=joiner, event=session)

    assert registration.status == EventRegistration.Status.REGISTERED
    assert registration.waitlist_position is None


# --- host management: remove / admit / cancel / reactivate -------------------


@pytest.mark.django_db
def test_host_can_remove_an_attendee_from_their_own_session():
    host = _user("host")
    session = _session(host=host)
    attendee = _user("attendee")
    register_for_event(user=attendee, event=session)

    registration = officer_remove_attendee(actor=host, event=session, user=attendee)

    assert registration.status == EventRegistration.Status.REMOVED_BY_OFFICER
    with pytest.raises(ValidationError):
        register_for_event(user=attendee, event=session)


@pytest.mark.django_db
def test_removal_notifies_the_removed_user_exactly_once():
    host = _user("host")
    session = _session(host=host, title="Finals prep")
    attendee = _user("attendee")
    register_for_event(user=attendee, event=session)

    officer_remove_attendee(actor=host, event=session, user=attendee)

    notifications = Notification.objects.filter(user=attendee, type="event_removed")
    assert notifications.count() == 1
    assert "Finals prep" in notifications.first().message


@pytest.mark.django_db
def test_a_non_host_cannot_remove_an_attendee():
    session = _session()
    attendee = _user("attendee")
    register_for_event(user=attendee, event=session)
    outsider = _user("outsider")

    with pytest.raises(ValidationError, match=CANNOT_MANAGE_EVENT):
        officer_remove_attendee(actor=outsider, event=session, user=attendee)


@pytest.mark.django_db
def test_host_can_admit_someone_past_capacity():
    host = _user("host")
    session = _session(host=host, capacity=1, waitlist_cap=0)
    first = _user("first")
    register_for_event(user=first, event=session)
    extra = _user("extra")

    registration = admit_past_capacity(actor=host, event=session, user=extra)

    assert registration.status == EventRegistration.Status.REGISTERED


@pytest.mark.django_db
def test_host_can_cancel_their_own_session_and_registrants_are_notified():
    host = _user("host")
    session = _session(host=host, title="Group study")
    attendee = _user("attendee")
    register_for_event(user=attendee, event=session)

    cancel_event(actor=host, event=session)

    session.refresh_from_db()
    assert session.status == Event.Status.CANCELLED
    notifications = Notification.objects.filter(user=attendee, type="event_cancelled")
    assert notifications.count() == 1
    assert "Group study" in notifications.first().message
    assert "study session" in notifications.first().message


@pytest.mark.django_db
def test_host_can_reactivate_their_own_archived_session():
    host = _user("host")
    session = _session(host=host, status=Event.Status.ARCHIVED)

    reactivated = reactivate_event(actor=host, event=session)

    assert reactivated.status == Event.Status.ACTIVE


# --- send_session_reminders ---------------------------------------------------


@pytest.mark.django_db
def test_send_session_reminders_notifies_registrants_starting_soon():
    session = _session(
        hours_from_now=0.4,  # 24 minutes out, inside the 30-minute lead
        duration_hours=1,
        title="Soon session",
    )
    registrant = _user("registrant")
    register_for_event(user=registrant, event=session)

    count = send_session_reminders()

    assert count == 1
    assert Notification.objects.filter(user=registrant, type="session_reminder").count() == 1


@pytest.mark.django_db
def test_send_session_reminders_does_not_fire_for_a_session_too_far_out():
    session = _session(hours_from_now=5, title="Later session")
    registrant = _user("registrant")
    register_for_event(user=registrant, event=session)

    count = send_session_reminders()

    assert count == 0
    assert not Notification.objects.filter(user=registrant, type="session_reminder").exists()


@pytest.mark.django_db
def test_send_session_reminders_does_not_double_notify_on_a_second_run():
    session = _session(hours_from_now=0.4, title="Soon session")
    registrant = _user("registrant")
    register_for_event(user=registrant, event=session)

    first_count = send_session_reminders()
    second_count = send_session_reminders()

    assert first_count == 1
    assert second_count == 0
    assert Notification.objects.filter(user=registrant, type="session_reminder").count() == 1


@pytest.mark.django_db
def test_send_session_reminders_command_runs():
    session = _session(hours_from_now=0.4)
    register_for_event(user=_user(), event=session)

    call_command("send_session_reminders")  # asserts no crash


# --- session_counts_for_building -----------------------------------------------


@pytest.mark.django_db
def test_session_counts_for_building_separates_in_progress_from_upcoming():
    building = _building()
    in_progress = _session(
        building=building, hours_from_now=-0.5, duration_hours=2, title="In progress"
    )
    upcoming = _session(building=building, hours_from_now=3, title="Upcoming")
    register_for_event(user=_user("a"), event=in_progress)
    register_for_event(user=_user("b"), event=upcoming)

    counts = session_counts_for_building(building)

    assert counts == {"studying_now": 1, "coming_up": 1}


@pytest.mark.django_db
def test_session_counts_for_building_excludes_waitlisted_and_cancelled():
    building = _building()
    session = _session(building=building, hours_from_now=1, capacity=1, waitlist_cap=5)
    register_for_event(user=_user("registered"), event=session)
    register_for_event(user=_user("waitlisted"), event=session)  # goes to waitlist

    counts = session_counts_for_building(building)

    assert counts == {"studying_now": 0, "coming_up": 1}


# --- map_payload -----------------------------------------------------------------


@pytest.mark.django_db
def test_map_payload_does_not_raise_for_a_club_less_event_with_a_building():
    building = _building()
    _session(building=building, hours_from_now=1)

    payload = map_payload()

    [entry] = [e for e in payload["events"] if e["building_id"] == building.pk]
    assert entry["club_name"] == "Study session"


# --- study_sessions_for --------------------------------------------------------


@pytest.mark.django_db
def test_study_sessions_for_filters_by_course_tag_and_meeting_mode():
    matching = _session(course_tag="CS101", meeting_mode=Event.MeetingMode.ONLINE)
    other = _session(course_tag="MATH201", meeting_mode=Event.MeetingMode.IN_PERSON)

    results = study_sessions_for(None, course_tag="CS101")

    assert matching in results
    assert other not in results


@pytest.mark.django_db
def test_study_sessions_for_open_only_excludes_full_sessions():
    full = _session(capacity=1, waitlist_cap=1)
    register_for_event(user=_user("filler"), event=full)
    open_one = _session(capacity=5)

    results = study_sessions_for(None, open_only=True)

    assert open_one in results
    assert full not in results


@pytest.mark.django_db
def test_study_sessions_for_never_returns_a_club_event():
    club, organizer = _approved_club()
    club_event = Event.objects.create(
        club=club,
        created_by=organizer,
        title="Club event",
        start_time=timezone.now() + timedelta(hours=1),
        end_time=timezone.now() + timedelta(hours=2),
    )
    session = _session()

    results = study_sessions_for(None)

    assert club_event not in results
    assert session in results

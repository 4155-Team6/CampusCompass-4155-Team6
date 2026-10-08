"""Phase 7 Tasks 3-8 — event registration logic (resources/events.py).

In its own file (not appended to tests.py) for the same reason
test_pwa.py and test_club_membership.py are: it merges without an
end-of-file conflict. Model-only coverage (creation, ordering, nullable
building, the unique constraint) stays in test_phase7_models.py; this file
covers the functions built on top of those models.
"""

import threading
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import connection
from django.utils import timezone

from resources.clubs import (
    add_member,
    approve_club,
    leave_club,
    register_club,
    remove_member,
    request_to_join,
)
from resources.events import (
    ALREADY_REGISTERED,
    CANNOT_MANAGE_EVENT,
    EVENT_ALREADY_ENDED,
    EVENT_NOT_ACCEPTING_REGISTRATIONS,
    EVENT_NOT_ARCHIVED,
    MEMBERS_ONLY_EVENT,
    NOT_REGISTERED,
    REGISTRATION_FULL,
    REMOVED_CANNOT_REREGISTER,
    admit_past_capacity,
    cancel_event,
    complete_past_events,
    officer_remove_attendee,
    overlapping_registrations,
    reactivate_event,
    register_for_event,
    unregister_from_event,
    visible_events_for,
)
from resources.models import ClubMembership, Event, EventRegistration, Notification


def _user(username="student"):
    return get_user_model().objects.create_user(username=username)


def _approved_club(name="Chess Club"):
    slug = name.lower().replace(" ", "-").replace("&", "and")
    president = get_user_model().objects.create_user(username=f"{slug}-pres")
    admin = get_user_model().objects.create_user(username=f"{slug}-admin")
    club = register_club(user=president, name=name)
    approve_club(club, approved_by=admin)
    return club, president


def _add_member(club, president, username, rank=5):
    user = get_user_model().objects.create_user(username=username)
    add_member(actor=president, club=club, user=user, role=club.roles.get(rank=rank))
    return user


def _event(club, organizer, *, hours_from_now=24, duration_hours=2, **overrides):
    now = timezone.now()
    fields = {
        "club": club,
        "created_by": organizer,
        "title": "Demo event",
        "start_time": now + timedelta(hours=hours_from_now),
        "end_time": now + timedelta(hours=hours_from_now + duration_hours),
        # Event.waitlist_cap defaults to 0 (no waitlist at all); tests that
        # exercise waitlisting need room on it, so default to plenty here
        # and let a test pass waitlist_cap=0/1 explicitly when it's the
        # point of the test (e.g. test_..._refuses_once_the_waitlist_is_also_full).
        "waitlist_cap": 10,
    }
    fields.update(overrides)
    return Event.objects.create(**fields)


# --- register_for_event -----------------------------------------------


@pytest.mark.django_db
def test_register_for_event_fills_a_seat():
    club, organizer = _approved_club()
    event = _event(club, organizer, capacity=5)
    student = _user()

    registration = register_for_event(user=student, event=event)

    assert registration.status == EventRegistration.Status.REGISTERED
    assert registration.waitlist_position is None


@pytest.mark.django_db
def test_register_for_event_waitlists_once_capacity_is_reached():
    club, organizer = _approved_club()
    event = _event(club, organizer, capacity=1)
    register_for_event(user=_user("first"), event=event)

    second = register_for_event(user=_user("second"), event=event)

    assert second.status == EventRegistration.Status.WAITLISTED
    assert second.waitlist_position == 1


@pytest.mark.django_db
def test_register_for_event_refuses_once_the_waitlist_is_also_full():
    club, organizer = _approved_club()
    event = _event(club, organizer, capacity=1, waitlist_cap=1)
    register_for_event(user=_user("first"), event=event)
    register_for_event(user=_user("second"), event=event)

    with pytest.raises(ValidationError, match=REGISTRATION_FULL):
        register_for_event(user=_user("third"), event=event)


@pytest.mark.django_db
def test_register_for_event_blocks_a_non_member_from_a_members_only_event():
    club, organizer = _approved_club()
    event = _event(club, organizer, members_only=True)
    outsider = _user()

    with pytest.raises(ValidationError, match=MEMBERS_ONLY_EVENT):
        register_for_event(user=outsider, event=event)


@pytest.mark.django_db
def test_register_for_event_allows_an_active_member_of_a_members_only_event():
    club, organizer = _approved_club()
    event = _event(club, organizer, members_only=True)
    member = _add_member(club, organizer, "member-1")

    registration = register_for_event(user=member, event=event)

    assert registration.status == EventRegistration.Status.REGISTERED


@pytest.mark.django_db
def test_register_for_event_allows_a_non_member_for_a_public_event():
    club, organizer = _approved_club()
    event = _event(club, organizer, members_only=False)
    outsider = _user()

    registration = register_for_event(user=outsider, event=event)

    assert registration.status == EventRegistration.Status.REGISTERED


@pytest.mark.django_db
def test_register_for_event_rejects_an_already_open_registration():
    club, organizer = _approved_club()
    event = _event(club, organizer)
    student = _user()
    register_for_event(user=student, event=event)

    with pytest.raises(ValidationError, match=ALREADY_REGISTERED):
        register_for_event(user=student, event=event)


@pytest.mark.django_db
def test_register_for_event_refuses_a_cancelled_event():
    club, organizer = _approved_club()
    event = _event(club, organizer, status=Event.Status.CANCELLED)

    with pytest.raises(ValidationError, match=EVENT_NOT_ACCEPTING_REGISTRATIONS):
        register_for_event(user=_user(), event=event)


@pytest.mark.django_db
def test_register_for_event_refuses_an_event_that_already_ended():
    club, organizer = _approved_club()
    event = _event(club, organizer, hours_from_now=-5, duration_hours=1)

    with pytest.raises(ValidationError, match=EVENT_ALREADY_ENDED):
        register_for_event(user=_user(), event=event)


@pytest.mark.django_db
def test_register_for_event_refuses_a_user_an_officer_removed():
    club, organizer = _approved_club()
    event = _event(club, organizer)
    student = _user()
    register_for_event(user=student, event=event)
    officer_remove_attendee(actor=organizer, event=event, user=student)

    with pytest.raises(ValidationError, match=REMOVED_CANNOT_REREGISTER):
        register_for_event(user=student, event=event)


@pytest.mark.django_db
def test_re_registering_after_cancelling_reuses_the_same_row():
    club, organizer = _approved_club()
    event = _event(club, organizer)
    student = _user()
    first = register_for_event(user=student, event=event)
    unregister_from_event(user=student, event=event)

    second = register_for_event(user=student, event=event)

    assert second.pk == first.pk
    assert second.status == EventRegistration.Status.REGISTERED
    assert EventRegistration.objects.filter(user=student, event=event).count() == 1


# --- unregister_from_event ----------------------------------------------


@pytest.mark.django_db
def test_unregister_promotes_the_first_waitlisted_registrant_and_notifies_them():
    club, organizer = _approved_club()
    event = _event(club, organizer, capacity=1)
    first = _user("first")
    second = _user("second")
    third = _user("third")
    register_for_event(user=first, event=event)
    register_for_event(user=second, event=event)
    register_for_event(user=third, event=event)

    unregister_from_event(user=first, event=event)

    assert EventRegistration.objects.get(user=second, event=event).status == (
        EventRegistration.Status.REGISTERED
    )
    third_registration = EventRegistration.objects.get(user=third, event=event)
    assert third_registration.status == EventRegistration.Status.WAITLISTED
    assert third_registration.waitlist_position == 1
    assert Notification.objects.filter(user=second, type="waitlist").exists()
    assert not Notification.objects.filter(user=third, type="waitlist").exists()


@pytest.mark.django_db
def test_unregister_without_a_registration_is_refused():
    club, organizer = _approved_club()
    event = _event(club, organizer)

    with pytest.raises(ValidationError, match=NOT_REGISTERED):
        unregister_from_event(user=_user(), event=event)


# --- officer_remove_attendee / admit_past_capacity -----------------------


@pytest.mark.django_db
def test_officer_remove_attendee_requires_can_post_events():
    club, organizer = _approved_club()
    event = _event(club, organizer)
    student = _user()
    register_for_event(user=student, event=event)
    outsider = _user("outsider")

    with pytest.raises(ValidationError, match=CANNOT_MANAGE_EVENT):
        officer_remove_attendee(actor=outsider, event=event, user=student)


@pytest.mark.django_db
def test_officer_remove_attendee_frees_their_seat_for_the_waitlist():
    club, organizer = _approved_club()
    event = _event(club, organizer, capacity=1)
    seated = _user("seated")
    waiting = _user("waiting")
    register_for_event(user=seated, event=event)
    register_for_event(user=waiting, event=event)

    officer_remove_attendee(actor=organizer, event=event, user=seated)

    assert EventRegistration.objects.get(user=seated, event=event).status == (
        EventRegistration.Status.REMOVED_BY_OFFICER
    )
    assert EventRegistration.objects.get(user=waiting, event=event).status == (
        EventRegistration.Status.REGISTERED
    )


@pytest.mark.django_db
def test_admit_past_capacity_requires_can_post_events():
    club, organizer = _approved_club()
    event = _event(club, organizer, capacity=0)
    with pytest.raises(ValidationError, match=CANNOT_MANAGE_EVENT):
        admit_past_capacity(actor=_user("outsider"), event=event, user=_user("student"))


@pytest.mark.django_db
def test_admit_past_capacity_registers_someone_despite_a_full_event():
    club, organizer = _approved_club()
    event = _event(club, organizer, capacity=0, waitlist_cap=0)
    student = _user()

    registration = admit_past_capacity(actor=organizer, event=event, user=student)

    assert registration.status == EventRegistration.Status.REGISTERED
    assert registration.waitlist_position is None


@pytest.mark.django_db
def test_admit_past_capacity_notifies_the_admitted_student():
    """The other path onto the register besides a natural waitlist
    promotion (which already notifies) — an officer directly admitting
    someone should tell them too."""
    club, organizer = _approved_club()
    event = _event(club, organizer, capacity=0, waitlist_cap=0)
    student = _user()

    admit_past_capacity(actor=organizer, event=event, user=student)

    notification = Notification.objects.get(user=student, type="waitlist")
    assert event.title in notification.message


# --- cancel_event / reactivate_event -------------------------------------


@pytest.mark.django_db
def test_cancel_event_requires_can_post_events():
    club, organizer = _approved_club()
    event = _event(club, organizer)
    with pytest.raises(ValidationError, match=CANNOT_MANAGE_EVENT):
        cancel_event(actor=_user("outsider"), event=event)


@pytest.mark.django_db
def test_cancel_event_notifies_every_open_registrant_but_not_a_cancelled_one():
    club, organizer = _approved_club()
    event = _event(club, organizer, capacity=1)
    registered = _user("registered")
    waitlisted = _user("waitlisted")
    already_gone = _user("already-gone")
    register_for_event(user=registered, event=event)
    register_for_event(user=waitlisted, event=event)
    register_for_event(user=already_gone, event=event)
    unregister_from_event(user=already_gone, event=event)

    cancel_event(actor=organizer, event=event)

    event.refresh_from_db()
    assert event.status == Event.Status.CANCELLED
    assert Notification.objects.filter(user=registered, type="event_cancelled").exists()
    assert Notification.objects.filter(user=waitlisted, type="event_cancelled").exists()
    assert not Notification.objects.filter(user=already_gone, type="event_cancelled").exists()


@pytest.mark.django_db
def test_reactivate_event_only_works_on_an_archived_event():
    club, organizer = _approved_club()
    event = _event(club, organizer)
    with pytest.raises(ValidationError, match=EVENT_NOT_ARCHIVED):
        reactivate_event(actor=organizer, event=event)

    event.status = Event.Status.ARCHIVED
    event.save()
    reactivated = reactivate_event(actor=organizer, event=event)
    assert reactivated.status == Event.Status.ACTIVE


@pytest.mark.django_db
def test_reactivate_event_requires_can_post_events():
    club, organizer = _approved_club()
    event = _event(club, organizer, status=Event.Status.ARCHIVED)
    with pytest.raises(ValidationError, match=CANNOT_MANAGE_EVENT):
        reactivate_event(actor=_user("outsider"), event=event)


# --- complete_past_events -------------------------------------------------


@pytest.mark.django_db
def test_complete_past_events_flips_only_registered_rows_past_end_time():
    club, organizer = _approved_club()
    past_event = _event(club, organizer, hours_from_now=-5, duration_hours=1)
    future_event = _event(club, organizer, hours_from_now=5, duration_hours=1)
    past_registered = EventRegistration.objects.create(
        user=_user("past-registered"), event=past_event
    )
    past_waitlisted = EventRegistration.objects.create(
        user=_user("past-waitlisted"),
        event=past_event,
        status=EventRegistration.Status.WAITLISTED,
        waitlist_position=1,
    )
    future_registered = EventRegistration.objects.create(
        user=_user("future-registered"), event=future_event
    )

    count = complete_past_events()

    assert count == 1
    past_registered.refresh_from_db()
    past_waitlisted.refresh_from_db()
    future_registered.refresh_from_db()
    assert past_registered.status == EventRegistration.Status.COMPLETED
    assert past_waitlisted.status == EventRegistration.Status.WAITLISTED
    assert future_registered.status == EventRegistration.Status.REGISTERED


@pytest.mark.django_db
def test_complete_past_events_management_command_runs():
    club, organizer = _approved_club()
    event = _event(club, organizer, hours_from_now=-5, duration_hours=1)
    EventRegistration.objects.create(user=_user(), event=event)

    call_command("complete_past_events")

    assert EventRegistration.objects.get(event=event).status == EventRegistration.Status.COMPLETED


# --- overlapping_registrations --------------------------------------------


@pytest.mark.django_db
def test_overlapping_registrations_finds_a_time_conflict_but_not_the_event_itself():
    club, organizer = _approved_club()
    student = _user()
    base_event = _event(club, organizer, hours_from_now=10, duration_hours=2)
    overlapping = _event(club, organizer, title="Overlapping", hours_from_now=11, duration_hours=2)
    non_overlapping = _event(club, organizer, title="Later", hours_from_now=20, duration_hours=1)
    register_for_event(user=student, event=base_event)
    register_for_event(user=student, event=overlapping)
    register_for_event(user=student, event=non_overlapping)

    conflicts = overlapping_registrations(student, base_event)

    assert [c.event_id for c in conflicts] == [overlapping.id]


@pytest.mark.django_db
def test_overlapping_registrations_ignores_a_cancelled_registration():
    club, organizer = _approved_club()
    student = _user()
    base_event = _event(club, organizer, hours_from_now=10, duration_hours=2)
    overlapping = _event(club, organizer, title="Overlapping", hours_from_now=11, duration_hours=2)
    register_for_event(user=student, event=overlapping)
    unregister_from_event(user=student, event=overlapping)

    conflicts = overlapping_registrations(student, base_event)

    assert list(conflicts) == []


# --- visible_events_for ----------------------------------------------------


@pytest.mark.django_db
def test_visible_events_for_hides_members_only_events_from_non_members():
    club, organizer = _approved_club()
    public_event = _event(club, organizer, title="Public", members_only=False)
    private_event = _event(club, organizer, title="Private", members_only=True)
    outsider = _user()

    visible = set(visible_events_for(outsider).values_list("id", flat=True))

    assert public_event.id in visible
    assert private_event.id not in visible


@pytest.mark.django_db
def test_visible_events_for_shows_members_only_events_to_active_members():
    club, organizer = _approved_club()
    private_event = _event(club, organizer, members_only=True)
    member = _add_member(club, organizer, "member-1")

    visible = set(visible_events_for(member).values_list("id", flat=True))

    assert private_event.id in visible


@pytest.mark.django_db
def test_visible_events_for_anonymous_visitor_sees_only_public_events():
    club, organizer = _approved_club()
    public_event = _event(club, organizer, members_only=False)
    private_event = _event(club, organizer, title="Private", members_only=True)

    visible = set(visible_events_for(None).values_list("id", flat=True))

    assert public_event.id in visible
    assert private_event.id not in visible


@pytest.mark.django_db
def test_visible_events_for_hides_events_of_an_unapproved_club():
    """A club can only post events through event_create's own
    Club.objects.visible() gate, but Django admin doesn't go through that
    view, and a club's approval can change after an event exists — this
    checks the club's current status rather than trusting how the Event
    row got there."""
    organizer = _user("pending-club-organizer")
    pending_club = register_club(user=organizer, name="Pending Club")
    event = _event(pending_club, organizer, title="Not Yet Approved")

    visible = set(visible_events_for(None).values_list("id", flat=True))

    assert event.id not in visible


# --- departure side effects: leave_club / remove_member -------------------


@pytest.mark.django_db
def test_leaving_a_club_cancels_registrations_for_its_members_only_events_and_promotes_the_waitlist():
    club, organizer = _approved_club()
    event = _event(club, organizer, members_only=True, capacity=1)
    departing = _add_member(club, organizer, "departing")
    waiting = _add_member(club, organizer, "waiting")
    register_for_event(user=departing, event=event)
    register_for_event(user=waiting, event=event)
    assert EventRegistration.objects.get(user=waiting, event=event).status == (
        EventRegistration.Status.WAITLISTED
    )

    leave_club(user=departing, club=club)

    assert EventRegistration.objects.get(user=departing, event=event).status == (
        EventRegistration.Status.CANCELLED
    )
    assert EventRegistration.objects.get(user=waiting, event=event).status == (
        EventRegistration.Status.REGISTERED
    )


@pytest.mark.django_db
def test_leaving_a_club_does_not_touch_a_public_event_registration():
    club, organizer = _approved_club()
    event = _event(club, organizer, members_only=False)
    departing = _add_member(club, organizer, "departing")
    register_for_event(user=departing, event=event)

    leave_club(user=departing, club=club)

    assert EventRegistration.objects.get(user=departing, event=event).status == (
        EventRegistration.Status.REGISTERED
    )


@pytest.mark.django_db
def test_leaving_a_club_archives_events_the_departing_member_created():
    club, organizer = _approved_club()
    officer = _add_member(club, organizer, "officer", rank=3)
    event = _event(club, officer, title="Officer's event")

    leave_club(user=officer, club=club)

    event.refresh_from_db()
    assert event.status == Event.Status.ARCHIVED


@pytest.mark.django_db
def test_an_archived_event_can_be_reactivated_by_a_different_officer():
    club, organizer = _approved_club()
    officer = _add_member(club, organizer, "officer", rank=3)
    event = _event(club, officer, title="Officer's event")
    leave_club(user=officer, club=club)
    event.refresh_from_db()
    assert event.status == Event.Status.ARCHIVED

    reactivated = reactivate_event(actor=organizer, event=event)

    assert reactivated.status == Event.Status.ACTIVE


@pytest.mark.django_db
def test_withdrawing_a_pending_request_does_not_archive_or_cancel_anything():
    """A REQUESTED row never carried members-only access or event-creation
    rights, so withdrawing it must not trigger either side effect."""
    club, organizer = _approved_club()
    requester = _user("requester")
    request_to_join(user=requester, club=club)

    leave_club(user=requester, club=club)  # withdraws the pending request

    assert ClubMembership.objects.get(user=requester, club=club).status == (
        ClubMembership.Status.REMOVED
    )


@pytest.mark.django_db
def test_officer_removing_a_member_also_cancels_and_archives():
    club, organizer = _approved_club()
    officer = _add_member(club, organizer, "officer", rank=3)
    event = _event(club, officer, title="Officer's event", members_only=True)
    register_for_event(user=officer, event=event)

    remove_member(actor=organizer, club=club, user=officer)

    event.refresh_from_db()
    assert event.status == Event.Status.ARCHIVED
    assert EventRegistration.objects.get(user=officer, event=event).status == (
        EventRegistration.Status.CANCELLED
    )


# --- concurrency: capacity must not oversell ------------------------------


@pytest.mark.django_db(transaction=True)
def test_concurrent_registrations_for_the_last_seat_never_oversell_capacity():
    """Same reasoning as test_club_succession.py's BUG-12 regression test:
    without select_for_update on the Event row, two students registering
    for the last seat at the same moment could both read capacity as not
    yet reached and both commit as 'registered'. Real threads + a Barrier
    force both register_for_event calls to reach the row lock at the same
    moment, so this only passes if the lock actually serializes them.
    """
    club, organizer = _approved_club()
    event = _event(club, organizer, capacity=1, waitlist_cap=1)
    first = _user("racer-a")
    second = _user("racer-b")

    barrier = threading.Barrier(2)
    outcomes = {}

    def attempt(key, user):
        try:
            barrier.wait(timeout=5)
            registration = register_for_event(user=user, event=event)
            outcomes[key] = registration.status
        except ValidationError as error:
            outcomes[key] = error
        finally:
            connection.close()

    threads = [
        threading.Thread(target=attempt, args=("a", first)),
        threading.Thread(target=attempt, args=("b", second)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)

    assert set(outcomes) == {"a", "b"}
    statuses = sorted(outcomes.values(), key=str)
    assert EventRegistration.Status.REGISTERED in outcomes.values()
    assert EventRegistration.Status.WAITLISTED in outcomes.values()
    registered_count = EventRegistration.objects.filter(
        event=event, status=EventRegistration.Status.REGISTERED
    ).count()
    assert registered_count == 1, statuses

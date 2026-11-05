"""Phase 7 Tasks 1-2 — Event and EventRegistration models.

In their own file (not appended to tests.py) for the same reason
test_pwa.py and test_club_membership.py are: it merges without an
end-of-file conflict. This file covers the models and seed_demo's wiring
only — the registration logic built on top (capacity/waitlist enforcement,
overlap warnings, members-only visibility, cancellation notifications, the
end-of-event registered -> completed flip) has its own file,
resources/test_events.py.
"""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import IntegrityError
from django.utils import timezone

from resources.clubs import approve_club, register_club
from resources.models import Building, Club, Event, EventRegistration


def _user(username="organizer"):
    return get_user_model().objects.create_user(username=username)


def _approved_club(name="Chess Club"):
    president = _user(username=f"{name}-pres".replace(" ", "-"))
    admin = get_user_model().objects.create_user(username=f"{name}-admin".replace(" ", "-"))
    club = register_club(user=president, name=name)
    approve_club(club, approved_by=admin)
    return club, president


# --- Event -------------------------------------------------------------


@pytest.mark.django_db
def test_event_creation_and_default_ordering():
    club, organizer = _approved_club()
    now = timezone.now()
    later = Event.objects.create(
        club=club,
        created_by=organizer,
        title="Later meetup",
        start_time=now + timedelta(days=2),
        end_time=now + timedelta(days=2, hours=1),
    )
    sooner = Event.objects.create(
        club=club,
        created_by=organizer,
        title="Sooner meetup",
        start_time=now + timedelta(days=1),
        end_time=now + timedelta(days=1, hours=1),
    )

    # Meta.ordering is start_time ascending — soonest first, not creation order.
    assert list(Event.objects.filter(club=club)) == [sooner, later]
    assert str(sooner) == f"Sooner meetup ({club.name})"
    assert sooner.status == Event.Status.ACTIVE
    assert sooner.capacity is None
    assert sooner.members_only is False


@pytest.mark.django_db
def test_event_event_type_defaults_to_other():
    """feature/event-type-filter, item 6: event_type is a flat category,
    unrelated to Resource's rank_tier-based Category, and defaults to
    OTHER for an event created without one."""
    club, organizer = _approved_club()
    event = Event.objects.create(
        club=club,
        created_by=organizer,
        title="Unspecified",
        start_time=timezone.now() + timedelta(days=1),
        end_time=timezone.now() + timedelta(days=1, hours=1),
    )

    assert event.event_type == Event.EventType.OTHER

    event.event_type = Event.EventType.FOOD
    event.save()
    event.refresh_from_db()
    assert event.event_type == Event.EventType.FOOD


@pytest.mark.django_db
def test_event_building_is_nullable_for_off_campus_events():
    club, organizer = _approved_club()
    now = timezone.now()
    event = Event.objects.create(
        club=club,
        created_by=organizer,
        title="Off-campus hike",
        location_detail="Meet at the trailhead",
        start_time=now,
        end_time=now + timedelta(hours=3),
    )
    assert event.building is None
    assert event.location_detail == "Meet at the trailhead"


@pytest.mark.django_db
def test_event_deleting_its_club_cascades_but_creator_deletion_does_not():
    """created_by is SET_NULL (FINDING-1 pattern): the plan says a departed
    organizer's events archive with their data intact, not disappear."""
    club, organizer = _approved_club()
    now = timezone.now()
    event = Event.objects.create(
        club=club, created_by=organizer, title="Meetup", start_time=now, end_time=now
    )

    organizer.delete()
    event.refresh_from_db()
    assert event.created_by_id is None
    assert Event.objects.filter(pk=event.pk).exists()

    club.delete()
    assert not Event.objects.filter(pk=event.pk).exists()


@pytest.mark.django_db
def test_event_deleting_its_building_demotes_it_to_standalone():
    club, organizer = _approved_club()
    building = Building.objects.create(
        name="EPIC",
        campus_number="0072",
        latitude=Decimal("35.308950"),
        longitude=Decimal("-80.741701"),
        building_type="academic",
    )
    now = timezone.now()
    event = Event.objects.create(
        club=club,
        created_by=organizer,
        title="Workshop",
        building=building,
        start_time=now,
        end_time=now,
    )

    building.delete()
    event.refresh_from_db()
    assert event.building_id is None
    assert Event.objects.filter(pk=event.pk).exists()


# --- EventRegistration ---------------------------------------------------


@pytest.mark.django_db
def test_event_registration_unique_per_user_and_event():
    club, organizer = _approved_club()
    now = timezone.now()
    event = Event.objects.create(
        club=club, created_by=organizer, title="Meetup", start_time=now, end_time=now
    )
    attendee = _user(username="attendee")

    EventRegistration.objects.create(user=attendee, event=event)
    with pytest.raises(IntegrityError):
        EventRegistration.objects.create(user=attendee, event=event)


@pytest.mark.django_db
def test_event_registration_default_status_and_str():
    club, organizer = _approved_club()
    now = timezone.now()
    event = Event.objects.create(
        club=club, created_by=organizer, title="Meetup", start_time=now, end_time=now
    )
    attendee = _user(username="attendee")

    registration = EventRegistration.objects.create(user=attendee, event=event)
    assert registration.status == EventRegistration.Status.REGISTERED
    assert registration.waitlist_position is None
    assert str(registration) == f"{attendee.username} @ {event.title} (registered)"


@pytest.mark.django_db
def test_event_registration_deleting_the_event_or_user_cascades():
    club, organizer = _approved_club()
    now = timezone.now()
    event = Event.objects.create(
        club=club, created_by=organizer, title="Meetup", start_time=now, end_time=now
    )
    attendee = _user(username="attendee")
    registration = EventRegistration.objects.create(user=attendee, event=event)

    attendee.delete()
    assert not EventRegistration.objects.filter(pk=registration.pk).exists()

    attendee2 = _user(username="attendee-2")
    registration2 = EventRegistration.objects.create(user=attendee2, event=event)
    event.delete()
    assert not EventRegistration.objects.filter(pk=registration2.pk).exists()


@pytest.mark.django_db
def test_a_student_can_hold_overlapping_registrations_for_different_events():
    """The plan only warns about this at registration time (not built yet);
    the model itself must not forbid it — (user, event) is the only unique
    constraint, nothing scoped across events."""
    club, organizer = _approved_club()
    now = timezone.now()
    event_a = Event.objects.create(
        club=club,
        created_by=organizer,
        title="A",
        start_time=now,
        end_time=now + timedelta(hours=2),
    )
    event_b = Event.objects.create(
        club=club,
        created_by=organizer,
        title="B",
        start_time=now,
        end_time=now + timedelta(hours=2),
    )
    attendee = _user(username="attendee")

    EventRegistration.objects.create(user=attendee, event=event_a)
    EventRegistration.objects.create(user=attendee, event=event_b)

    assert EventRegistration.objects.filter(user=attendee).count() == 2


# --- seed_demo -------------------------------------------------------------


@pytest.mark.django_db
def test_seed_demo_creates_events_for_the_real_seeded_clubs():
    call_command("seed_demo")

    assert Event.objects.filter(club__isnull=False).count() == 10
    # The seeded study sessions, not the demo room sessions (one per demo room booking).
    assert (
        Event.objects.filter(
            club__isnull=True,
            event_type=Event.EventType.STUDY_GROUP,
            room_bookings__isnull=True,
        ).count()
        == 2
    )
    robotics = Club.objects.get(name="Charlotte Robotics Club")
    titles = set(Event.objects.filter(club=robotics).values_list("title", flat=True))
    assert titles == {"Intro to Arduino Workshop", "Robotics Officer Planning Meeting"}

    cancelled = Event.objects.get(title="Knife Skills Class")
    assert cancelled.status == Event.Status.CANCELLED
    assert cancelled.created_by.username == "test-0003"  # Culinary Creators Club's president

    members_only = Event.objects.get(title="Robotics Officer Planning Meeting")
    assert members_only.members_only is True

    arduino = Event.objects.get(title="Intro to Arduino Workshop")
    assert arduino.event_type == Event.EventType.STUDY


@pytest.mark.django_db
def test_seed_demo_is_idempotent_for_events():
    call_command("seed_demo")
    first_count = Event.objects.count()
    first_ids = set(Event.objects.values_list("id", flat=True))

    call_command("seed_demo")

    assert Event.objects.count() == first_count
    assert set(Event.objects.values_list("id", flat=True)) == first_ids

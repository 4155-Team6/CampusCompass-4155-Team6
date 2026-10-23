"""Phase 18 task 11 (Group E): ``check_seed_drift`` covers the expanded seed and exits non-zero
on drift. Every test seeds a throwaway test database with ``seed_demo --full``."""

from datetime import timedelta
from io import StringIO

import pytest
from django.core.management import CommandError, call_command
from django.utils import timezone

from resources.models import (
    BuildingAccessWindow,
    Club,
    Event,
    EventRegistration,
    Resource,
    Screening,
)
from resources.seed_demo_expansion_data import EXTRA_CLUBS, EXTRA_REGISTRATIONS

pytestmark = pytest.mark.django_db


@pytest.fixture
def seeded():
    call_command("seed_demo", "--full", verbosity=0, stdout=StringIO())


def drift():
    """Run the check; returns (exit-was-non-zero, printed text)."""
    out = StringIO()
    try:
        call_command("check_seed_drift", stdout=out)
    except CommandError:
        return True, out.getvalue()
    return False, out.getvalue()


def test_a_freshly_seeded_database_has_no_drift(seeded):
    failed, text = drift()
    assert not failed and "No drift found." in text
    # The expanded sections really ran (not silently skipped).
    for heading in (
        "Checking expansion clubs, roles and members...",
        "Checking featured clubs...",
        "Checking expansion events...",
        "Checking event registrations...",
        "Checking Student Union Theater screenings...",
        "Checking door-access windows and calendar periods...",
    ):
        assert heading in text


def test_deleting_an_expansion_club_is_drift(seeded):
    name = EXTRA_CLUBS[0]["name"]
    Club.objects.get(name=name).delete()
    failed, text = drift()
    assert failed
    assert f"[MISSING] Club not in db: {name}" in text


def test_changing_one_screening_time_is_drift(seeded):
    screening = Screening.objects.order_by("start_time").first()
    screening.start_time += timedelta(minutes=30)
    screening.save()
    failed, text = drift()
    assert failed
    assert "[EXTRA] Screening" in text and "not at one of the seed's showtimes" in text


def test_removing_one_registration_is_drift(seeded):
    row = EXTRA_REGISTRATIONS[0]
    EventRegistration.objects.get(user__username=row["user"], event__title=row["title"]).delete()
    failed, text = drift()
    assert failed
    assert f"[MISSING] Registration {row['user']} for '{row['title']}'" in text


def test_a_changed_club_role_flag_is_drift(seeded):
    club = Club.objects.get(name=EXTRA_CLUBS[0]["name"])
    club.roles.filter(title="Member").update(can_manage_members=True)
    failed, text = drift()
    assert failed and "Role 'Member'" in text and "can_manage_members" in text


def test_an_event_that_lost_its_resource_link_is_drift(seeded):
    event = Event.objects.exclude(resource=None).first()
    Event.objects.filter(pk=event.pk).update(resource=None)
    failed, text = drift()
    assert failed and f"Event '{event.title}'" in text and "resource" in text


def test_a_deleted_door_access_window_is_drift(seeded):
    window = BuildingAccessWindow.objects.order_by("pk").first()
    name = window.building.name
    window.delete()
    failed, text = drift()
    assert failed and f"on '{name}'" in text and "Access window" in text


def test_no_featured_club_is_drift(seeded):
    Event.objects.filter(club__isnull=False).update(status=Event.Status.CANCELLED)
    failed, text = drift()
    assert failed and "featured_clubs()" in text


def test_a_lean_seed_skips_the_expanded_checks_and_still_passes():
    call_command("seed_demo", verbosity=0, stdout=StringIO())
    failed, text = drift()
    assert not failed
    assert "Expanded seed not loaded" in text


def test_the_theater_exists_for_the_screening_check(seeded):
    assert Resource.objects.filter(name="Student Union Theater").exists()


@pytest.mark.parametrize("hour", [0.5, 3, 7, 12, 17, 20, 21.9, 23.5])
def test_a_fresh_seed_has_no_drift_at_any_hour_of_the_day(hour, monkeypatch):
    """The seed re-anchors events to today, and an event that has already ended cannot be
    registered for, so a seed run late in the day skips those registrations. The check must expect
    the same, at every hour (this failed every evening, e.g. for a 7 PM event, before it did)."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from django.utils import timezone

    moment = datetime(
        2026, 10, 22, int(hour), int(hour % 1 * 60), tzinfo=ZoneInfo("America/New_York")
    )
    monkeypatch.setattr(timezone, "now", lambda: moment)
    call_command("seed_demo", "--full", verbosity=0, stdout=StringIO())
    failed, text = drift()
    assert not failed and "No drift found." in text, text[-600:]


def test_a_missing_registration_for_an_event_still_to_come_is_still_drift(seeded):
    """The evening exemption is only for events that have ended."""
    row = next(r for r in EXTRA_REGISTRATIONS if r["title"] == "Fall Involvement Fair")
    event = Event.objects.get(title=row["title"])
    assert event.end_time > timezone.now()
    EventRegistration.objects.get(user__username=row["user"], event=event).delete()
    failed, text = drift()
    assert failed and f"Registration {row['user']} for '{row['title']}'" in text


def test_deleting_one_screening_is_drift(seeded):
    Screening.objects.order_by("start_time").first().delete()
    failed, text = drift()
    assert failed and "[MISSING] 1 Student Union Theater showtime(s)" in text

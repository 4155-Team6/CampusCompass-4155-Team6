"""Phase 16 v2, step 5: ONE reminder per room session."""

import itertools
from datetime import datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model

from resources import events, rooms
from resources.accounts import mark_email_confirmed
from resources.events import register_for_event
from resources.models import Building, Notification, RoomBooking, StudyRoom

EASTERN = ZoneInfo("America/New_York")
User = get_user_model()
_n = itertools.count(1)
START = datetime(2027, 1, 12, 10, 0, tzinfo=EASTERN)
BOOKED_AT = datetime(2027, 1, 11, 12, 0, tzinfo=EASTERN)
NOW = datetime(2027, 1, 12, 9, 40, tzinfo=EASTERN)  # twenty minutes before the start


def person():
    u = User.objects.create_user(username=f"r{next(_n)}", password="pw")
    mark_email_confirmed(u)
    return u


@pytest.fixture
def setup(db, monkeypatch):
    monkeypatch.setattr(events.timezone, "now", lambda: NOW)
    building = Building.objects.create(
        name="Hall",
        campus_number="1",
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
        building_type="academic",
        typical_open_time=time(8),
        typical_close_time=time(22),
    )
    room = StudyRoom.objects.create(building=building, name="Pod", capacity=6)
    host, guest = person(), person()
    booking = rooms.book_room(host, room, START, 2, now=BOOKED_AT)
    register_for_event(user=guest, event=booking.event)
    return booking, host, guest


def reminders(user):
    return Notification.objects.filter(user=user, type__in=("session_reminder", "room_reminder"))


def run_session():
    return events.send_session_reminders()


def run_room():
    return rooms.send_room_reminders(now=NOW)


@pytest.mark.django_db
@pytest.mark.parametrize("order", ["session_first", "room_first"])
def test_each_person_gets_one_reminder_in_either_job_order_and_on_repeat_runs(setup, order):
    booking, host, guest = setup
    jobs = [run_session, run_room] if order == "session_first" else [run_room, run_session]
    for _ in range(2):  # a repeated run of the whole job
        for job in jobs:
            job()
    for user in (host, guest):
        kinds = list(reminders(user).values_list("type", flat=True))
        assert kinds == ["session_reminder"], (order, user, kinds)


@pytest.mark.django_db
def test_the_room_reminder_does_not_fire_for_a_booking_that_has_a_session(setup):
    assert run_room() == 0


@pytest.mark.django_db
def test_a_booking_without_a_session_still_gets_its_room_reminder_once(setup):
    booking, host, guest = setup
    other = person()
    legacy = RoomBooking.objects.create(
        room=booking.room,
        user=other,
        start_time=START.replace(hour=12),
        end_time=START.replace(hour=13),
    )
    late = datetime(2027, 1, 12, 11, 40, tzinfo=EASTERN)
    assert rooms.send_room_reminders(now=late) == 1
    assert rooms.send_room_reminders(now=late) == 0
    assert list(reminders(other).values_list("type", flat=True)) == ["room_reminder"]
    legacy.refresh_from_db()
    assert legacy.reminder_sent_at is not None


@pytest.mark.django_db
def test_a_moved_session_is_reminded_again_for_its_new_time(setup, monkeypatch):
    booking, host, guest = setup
    run_session()
    assert reminders(guest).count() == 1
    rooms.move_booking(host, booking, booking.room, START.replace(hour=14), now=BOOKED_AT)
    later = datetime(2027, 1, 12, 13, 40, tzinfo=EASTERN)
    monkeypatch.setattr(events.timezone, "now", lambda: later)
    run_session()
    assert reminders(guest).count() == 2

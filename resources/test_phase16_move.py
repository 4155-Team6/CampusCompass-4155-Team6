"""Phase 16 v2, step 4 (server side): moving a booking and its session together."""

import itertools
from datetime import date, datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError

from resources import events, rooms
from resources.accounts import mark_email_confirmed
from resources.events import register_for_event
from resources.models import (
    Building,
    Event,
    EventRegistration,
    Notification,
    RoomBlock,
    RoomBooking,
    StudyRoom,
)

EASTERN = ZoneInfo("America/New_York")
User = get_user_model()
_n = itertools.count(1)
NOW = datetime(2027, 1, 11, 12, 0, tzinfo=EASTERN)
DAY = date(2027, 1, 12)


def at(hour, minute=0, day=DAY):
    return datetime.combine(day, time(hour, minute), tzinfo=EASTERN)


def person():
    u = User.objects.create_user(username=f"m{next(_n)}", password="pw")
    mark_email_confirmed(u)
    return u


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(events.timezone, "now", lambda: NOW)


@pytest.fixture
def building(db):
    return Building.objects.create(
        name=f"Hall {next(_n)}",
        campus_number="1",
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
        building_type="academic",
        typical_open_time=time(8),
        typical_close_time=time(22),
    )


def room(building, **kw):
    return StudyRoom.objects.create(
        building=building, name=f"R{next(_n)}", capacity=kw.pop("capacity", 6), **kw
    )


def book(r, u, start, n=2):
    return rooms.book_room(u, r, start, n, now=NOW)


def move(u, booking, r, start):
    return rooms.move_booking(u, booking, r, start, now=NOW)


@pytest.mark.django_db
def test_move_takes_the_booking_and_its_session_to_the_new_slot_and_tells_registrants(building):
    a, b, host, guest = room(building, floor="1"), room(building, floor="3"), person(), person()
    booking = book(a, host, at(10))
    register_for_event(user=guest, event=booking.event)
    moved = move(host, booking, b, at(14))
    event = Event.objects.get(pk=booking.event_id)
    assert (moved.room, moved.start_time, moved.end_time) == (b, at(14), at(15))
    assert (event.start_time, event.end_time, event.location_detail) == (
        at(14),
        at(15),
        f"{b.name}, floor 3",
    )
    [note] = Notification.objects.filter(user=guest, type="room_moved")
    assert "moved to" in note.message and "2:00 PM to 3:00 PM" in note.message
    assert not Notification.objects.filter(user=host, type="room_moved").exists()
    # the old slot is free again, at once
    assert book(a, person(), at(10)).status == "confirmed"


@pytest.mark.django_db
def test_move_within_the_same_room_works_and_keeps_the_length(building):
    a, host = room(building), person()
    booking = book(a, host, at(10), 1)
    moved = move(host, booking, a, at(16))
    assert moved.end_time - moved.start_time == rooms.SLOT_LENGTH and moved.start_time == at(16)


@pytest.mark.django_db
def test_a_taken_target_keeps_the_old_slot_and_says_so(building):
    a, host, other = room(building), person(), person()
    booking = book(a, host, at(10))
    book(a, other, at(14))
    with pytest.raises(ValidationError) as caught:
        move(host, booking, a, at(14, 30))
    assert caught.value.messages == [rooms.MOVE_SLOT_TAKEN]
    booking.refresh_from_db()
    assert (booking.start_time, booking.status) == (at(10), "confirmed")
    assert Event.objects.get(pk=booking.event_id).start_time == at(10)


@pytest.mark.django_db
def test_every_booking_rule_still_applies_to_a_move_and_leaves_things_as_they_were(building):
    a, host = room(building), person()
    booking = book(a, host, at(10))
    RoomBlock.objects.create(room=a, start_time=at(14), end_time=at(15), reason="x")
    for start, message in [
        (at(14), rooms.SLOT_BLOCKED),
        (at(9, 15), rooms.NOT_A_SLOT),
        (at(10), rooms.MOVE_SAME_PLACE),
    ]:
        with pytest.raises(ValidationError) as caught:
            move(host, booking, a, start)
        assert caught.value.messages == [message]
    booking.refresh_from_db()
    assert booking.start_time == at(10)


@pytest.mark.django_db
def test_a_move_cannot_make_a_run_of_four_or_host_two_rooms_at_once(building):
    a, b, host = room(building), room(building), person()
    booking = book(a, host, at(10), 2)
    book(b, host, at(15), 2)  # 15:00-16:00
    for start in (at(14), at(16)):  # touching the other booking before it and after it
        with pytest.raises(ValidationError) as caught:
            move(host, booking, a, start)
        assert caught.value.messages == [rooms.MOVE_SLOT_TAKEN]
    with pytest.raises(ValidationError):
        move(host, booking, a, at(15, 30))  # overlapping my own other booking
    assert move(host, booking, a, at(13)).start_time == at(13)  # a gap is fine


@pytest.mark.django_db
def test_only_the_host_can_move_and_a_cancelled_booking_cannot(building):
    a, host = room(building), person()
    booking = book(a, host, at(10))
    with pytest.raises(ValidationError) as caught:
        move(person(), booking, a, at(14))
    assert caught.value.messages == [rooms.CANNOT_MOVE_BOOKING]
    rooms.cancel_booking(booking, host, now=NOW)
    with pytest.raises(ValidationError) as gone:
        move(host, booking, a, at(14))
    assert gone.value.messages == [rooms.BOOKING_NOT_ACTIVE]


@pytest.mark.django_db
def test_a_room_too_small_for_the_people_who_joined_refuses_the_move(building):
    big, tiny, host = room(building, capacity=6), room(building, capacity=2), person()
    booking = book(big, host, at(10))
    for _ in range(2):
        register_for_event(user=person(), event=booking.event)
    with pytest.raises(ValidationError) as caught:
        move(host, booking, tiny, at(14))
    assert caught.value.messages == [rooms.MOVE_ROOM_TOO_SMALL]
    booking.refresh_from_db()
    assert booking.room == big


@pytest.mark.django_db
def test_moving_restarts_the_reminders_for_the_new_time(building):
    a, host, guest = room(building), person(), person()
    booking = book(a, host, at(10))
    register_for_event(user=guest, event=booking.event)
    EventRegistration.objects.filter(event=booking.event).update(
        reminder_sent=True, hour_reminder_emailed_at=NOW
    )
    RoomBooking.objects.filter(pk=booking.pk).update(reminder_sent_at=NOW)
    move(host, booking, a, at(14))
    booking.refresh_from_db()
    assert booking.reminder_sent_at is None
    assert not EventRegistration.objects.filter(
        event=booking.event, hour_reminder_emailed_at__isnull=False
    ).exists()


@pytest.mark.django_db
def test_the_naive_start_is_a_programming_error(building):
    a, host = room(building), person()
    booking = book(a, host, at(10))
    with pytest.raises(ValueError):
        rooms.move_booking(host, booking, a, datetime(2027, 1, 12, 14), now=NOW)


@pytest.mark.django_db(transaction=True)
def test_a_move_racing_a_booking_for_the_same_slot_has_exactly_one_winner(building):
    import threading

    from django.db import connection

    a, host, rival = room(building), person(), person()
    booking = book(a, host, at(10))
    barrier, outcomes = threading.Barrier(2), []

    def mover():
        try:
            barrier.wait(timeout=10)
            move(host, booking, a, at(14))
            outcomes.append("moved")
        except ValidationError as error:
            outcomes.append(error.messages[0])
        finally:
            connection.close()

    def booker():
        try:
            barrier.wait(timeout=10)
            book(a, rival, at(14))
            outcomes.append("booked")
        except ValidationError as error:
            outcomes.append(error.messages[0])
        finally:
            connection.close()

    threads = [threading.Thread(target=mover), threading.Thread(target=booker)]
    [t.start() for t in threads]
    [t.join(timeout=30) for t in threads]
    assert sorted(outcomes) in (
        sorted(["moved", rooms.SLOT_TAKEN]),
        sorted(["booked", rooms.MOVE_SLOT_TAKEN]),
    )
    confirmed = RoomBooking.objects.filter(status="confirmed", start_time=at(14)).count()
    assert confirmed == 1
    # whoever lost still has a coherent booking: the host's session matches the host's booking
    booking.refresh_from_db()
    assert Event.objects.get(pk=booking.event_id).start_time == booking.start_time


@pytest.mark.django_db
def test_shifting_a_booking_by_one_slot_into_its_own_old_time_is_allowed(building):
    a, host = room(building), person()
    booking = book(a, host, at(10), 2)  # 10:00-11:00
    moved = move(host, booking, a, at(10, 30))  # now 10:30-11:30, overlapping where it was
    assert (moved.start_time, moved.end_time) == (at(10, 30), at(11, 30))
    assert Event.objects.get(pk=booking.event_id).start_time == at(10, 30)

"""Phase 16 v2, step 3: at most two slots in a row, no two hosted rooms at once, and joining."""

import itertools
from datetime import date, datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import Client
from django.urls import reverse

from resources import events, rooms
from resources.accounts import mark_email_confirmed
from resources.events import overlapping_registrations, register_for_event
from resources.models import Building, EventRegistration, RoomBooking, StudyRoom

EASTERN = ZoneInfo("America/New_York")
User = get_user_model()
_n = itertools.count(1)
NOW = datetime(2027, 1, 11, 12, 0, tzinfo=EASTERN)
DAY = date(2027, 1, 12)


def at(hour, minute=0, day=DAY):
    return datetime.combine(day, time(hour, minute), tzinfo=EASTERN)


def person():
    u = User.objects.create_user(username=f"p{next(_n)}", password="pw")
    mark_email_confirmed(u)
    return u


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


def room(building):
    return StudyRoom.objects.create(building=building, name=f"R{next(_n)}", capacity=6)


def book(r, u, start, n):
    return rooms.book_room(u, r, start, n, now=NOW)


def refused(r, u, start, n, message):
    with pytest.raises(ValidationError) as caught:
        book(r, u, start, n)
    assert caught.value.messages == [message]


@pytest.mark.django_db
def test_two_adjacent_two_slot_bookings_in_one_room_are_refused(building):
    r, u = room(building), person()
    book(r, u, at(10), 2)
    refused(r, u, at(11), 2, rooms.TOO_LONG_A_RUN)
    assert RoomBooking.objects.filter(user=u).count() == 1


@pytest.mark.django_db
def test_adjacent_bookings_in_different_rooms_are_one_run_too(building):
    a, b, u = room(building), room(building), person()
    book(a, u, at(10), 2)
    refused(b, u, at(11), 1, rooms.TOO_LONG_A_RUN)  # 10:00-11:00 then 11:00-11:30 in another room
    refused(b, u, at(9, 30), 1, rooms.TOO_LONG_A_RUN)  # touching from the front


@pytest.mark.django_db
def test_two_single_slots_side_by_side_are_a_run_of_two_and_allowed(building):
    a, b, u = room(building), room(building), person()
    book(a, u, at(10), 1)
    book(b, u, at(10, 30), 1)
    refused(a, u, at(11), 1, rooms.TOO_LONG_A_RUN)  # a third in a row


@pytest.mark.django_db
def test_a_chain_is_followed_through_the_middle(building):
    a, u = room(building), person()
    book(a, u, at(10), 1)
    book(a, u, at(11), 1)  # a gap of one slot: not a run
    refused(a, u, at(10, 30), 1, rooms.TOO_LONG_A_RUN)  # fills the gap: 10:00-11:30 is three slots


@pytest.mark.django_db
def test_a_gap_of_one_slot_or_another_day_is_fine_up_to_three_bookings(building):
    r, u = room(building), person()
    book(r, u, at(10), 2)
    book(r, u, at(11, 30), 2)  # a half-hour gap
    book(r, u, at(10, day=date(2027, 1, 13)), 2)  # tomorrow
    refused(r, u, at(15), 1, rooms.TOO_MANY_BOOKINGS)  # but only three active bookings


@pytest.mark.django_db
def test_a_cancelled_neighbour_does_not_count(building):
    r, u = room(building), person()
    first = book(r, u, at(10), 2)
    rooms.cancel_booking(first, u, now=NOW)
    book(r, u, at(11), 2)


@pytest.mark.django_db
def test_you_cannot_host_two_rooms_at_the_same_time(building):
    a, b, u = room(building), room(building), person()
    book(a, u, at(10), 2)
    refused(b, u, at(10, 30), 1, rooms.ALREADY_HOSTING_THEN)
    refused(b, u, at(10), 2, rooms.ALREADY_HOSTING_THEN)
    book(b, u, at(12), 1)  # another time is fine


@pytest.mark.django_db
def test_two_students_can_each_host_a_room_at_the_same_time(building):
    a, b = room(building), room(building)
    book(a, person(), at(10), 2)
    book(b, person(), at(10), 2)


@pytest.mark.django_db
def test_the_limits_are_per_student(building):
    r = room(building)
    book(r, person(), at(10), 2)
    book(r, person(), at(11), 2)  # someone else's neighbour is not your run


@pytest.mark.django_db
def test_joining_someones_session_does_not_count_toward_the_booking_limit(building, monkeypatch):
    monkeypatch.setattr(events.timezone, "now", lambda: NOW)
    r, u = room(building), person()
    for hour in (10, 12, 14):
        book(r, u, at(hour), 1)
    host = person()
    session = book(r, host, at(16), 2).event
    register_for_event(user=u, event=session)  # allowed: a join is not a booking
    assert EventRegistration.objects.get(user=u, event=session).status == "registered"
    refused(r, u, at(18), 1, rooms.TOO_MANY_BOOKINGS)  # the booking limit is still three


@pytest.mark.django_db
def test_joining_a_session_that_overlaps_another_is_allowed_with_the_existing_warning(
    building, monkeypatch
):
    """The existing rule (events.overlapping_registrations) only warns on the event page; it does
    not forbid. Joining follows it unchanged."""
    monkeypatch.setattr(events.timezone, "now", lambda: NOW)
    a, b, u = room(building), room(building), person()
    mine = book(a, u, at(10), 2).event
    theirs = book(b, person(), at(10, 30), 2).event
    register_for_event(user=u, event=theirs)
    assert [r.event for r in overlapping_registrations(u, theirs)] == [mine]
    client = Client()
    client.force_login(u)
    assert (
        "this overlaps with"
        in client.get(reverse("event_detail", args=[theirs.pk])).content.decode()
    )

"""Phase 16 step 2: slot generation and the booking rules (resources/rooms.py)."""

import itertools
import threading
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from io import StringIO
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from resources import events, rooms
from resources.models import (
    Building,
    BuildingAccessWindow,
    CalendarPeriod,
    Club,
    Event,
    EventRegistration,
    Notification,
    RoomBlock,
    RoomBooking,
    StudyRoom,
)
from resources.room_rules import ROOM_MAX_ACTIVE_BOOKINGS
from resources.rooms import SlotState

EASTERN = ZoneInfo("America/New_York")
User = get_user_model()
_names = itertools.count(1)

# A Monday, noon. Tuesday 2027-01-12 is the day most tests book.
NOW = datetime(2027, 1, 11, 12, 0, tzinfo=EASTERN)
TUESDAY = date(2027, 1, 12)


def at(day, hour, minute=0):
    return datetime.combine(day, time(hour, minute), tzinfo=EASTERN)


def make_building(open_at=time(8), close_at=time(22), **overrides):
    fields = {
        "name": f"Hall {next(_names)}",
        "campus_number": "0001",
        "latitude": Decimal("35.305808"),
        "longitude": Decimal("-80.732184"),
        "building_type": "academic",
        "typical_open_time": open_at,
        "typical_close_time": close_at,
    }
    fields.update(overrides)
    return Building.objects.create(**fields)


def make_room(building=None, **overrides):
    fields = {
        "building": building or make_building(),
        "name": f"Room {next(_names)}",
        "capacity": 4,
    }
    fields.update(overrides)
    return StudyRoom.objects.create(**fields)


def make_user(**overrides):
    return User.objects.create_user(username=f"u{next(_names)}", password="pw", **overrides)


def add_window(building, day_type, start, end, level="open", schedule="term"):
    return BuildingAccessWindow.objects.create(
        building=building,
        schedule_type=schedule,
        day_type=day_type,
        start_time=start,
        end_time=end,
        access_level=level,
    )


def book(room, user, start, n=1, now=NOW):
    return rooms.book_room(user, room, start, n, now=now)


def rejected(room, user, start, n, message, now=NOW):
    with pytest.raises(ValidationError) as caught:
        rooms.book_room(user, room, start, n, now=now)
    assert caught.value.messages == [message]


# --- slot generation -------------------------------------------------------------


@pytest.mark.django_db
def test_slots_run_from_open_to_close_in_30_minute_steps():
    day = rooms.slots_for_day(make_building(time(8), time(22)), TUESDAY)
    assert not day.placeholder
    assert len(day.slots) == 28
    assert (day.slots[0].start, day.slots[0].end) == (at(TUESDAY, 8), at(TUESDAY, 8, 30))
    assert day.slots[-1].end == at(TUESDAY, 22)


@pytest.mark.django_db
def test_a_close_after_midnight_belongs_to_the_opening_day_typical_hours():
    # Atkins-style: open 7 AM, close 2 AM.
    building = make_building(time(7), time(2))
    tuesday = rooms.slots_for_day(building, TUESDAY).slots
    assert len(tuesday) == 38
    assert tuesday[-1].end == at(date(2027, 1, 13), 2)
    wednesday = rooms.slots_for_day(building, date(2027, 1, 13)).slots
    assert wednesday[0].start == at(date(2027, 1, 13), 7)  # no 12 AM slot of its own


@pytest.mark.django_db
def test_a_close_after_midnight_belongs_to_the_opening_day_door_access_windows():
    building = make_building(None, None)
    add_window(building, "tuesday", time(7), time(23, 59, 59))
    add_window(building, "wednesday", time(0), time(2), level="id_required")
    add_window(building, "wednesday", time(7), time(23, 59, 59))
    tuesday = rooms.slots_for_day(building, TUESDAY).slots
    assert tuesday[0].start == at(TUESDAY, 7)
    assert tuesday[-1].end == at(date(2027, 1, 13), 2)
    assert len(tuesday) == 38
    wednesday = rooms.slots_for_day(building, date(2027, 1, 13)).slots
    assert wednesday[0].start == at(date(2027, 1, 13), 7)


@pytest.mark.django_db
def test_a_closed_day_has_no_slots():
    building = make_building(None, None)
    add_window(building, "weekday", time(8), time(17))
    assert rooms.slots_for_day(building, date(2027, 1, 16)).slots == []  # a Saturday
    assert not rooms.slots_for_day(building, date(2027, 1, 16)).placeholder


@pytest.mark.django_db
def test_a_holiday_has_no_slots():
    building = make_building()
    CalendarPeriod.objects.create(
        name="Closed", kind="holiday", start_date=TUESDAY, end_date=TUESDAY
    )
    assert rooms.slots_for_day(building, TUESDAY).slots == []


@pytest.mark.django_db
def test_unknown_hours_use_labelled_placeholder_hours():
    building = make_building(None, None)
    day = rooms.slots_for_day(building, TUESDAY)
    assert day.placeholder is True
    assert (day.slots[0].start, day.slots[-1].end) == (at(TUESDAY, 9), at(TUESDAY, 17))
    assert rooms.open_rooms(building, TUESDAY, now=NOW).placeholder is True


@pytest.mark.django_db
def test_spring_forward_day_has_one_hour_fewer_of_slots():
    # Saturday 2027-03-13 20:00 to Sunday 04:00 crosses the 2 AM change: 7 real hours.
    building = make_building(time(20), time(4))
    slots = rooms.slots_for_day(building, date(2027, 3, 13)).slots
    assert len(slots) == 14
    assert slots[0].start == at(date(2027, 3, 13), 20)
    assert slots[-1].end == at(date(2027, 3, 14), 4)
    assert slots[-1].end.utcoffset() == timedelta(hours=-4)
    assert all(
        a.end.astimezone(UTC) == b.start.astimezone(UTC)
        for a, b in zip(slots, slots[1:], strict=False)
    )


@pytest.mark.django_db
def test_fall_back_day_has_one_hour_more_of_slots():
    # Saturday 2027-11-06 20:00 to Sunday 04:00 crosses the repeated hour: 9 real hours.
    building = make_building(time(20), time(4))
    slots = rooms.slots_for_day(building, date(2027, 11, 6)).slots
    assert len(slots) == 18
    assert slots[-1].end == at(date(2027, 11, 7), 4)
    assert slots[-1].end.utcoffset() == timedelta(hours=-5)
    assert all(
        a.end.astimezone(UTC) == b.start.astimezone(UTC)
        for a, b in zip(slots, slots[1:], strict=False)
    )


@pytest.mark.django_db
def test_a_booking_across_the_spring_forward_gap_is_two_real_slots():
    building = make_building(time(20), time(4))
    room = make_room(building)
    now = at(date(2027, 3, 10), 12)
    # 01:30 EST and 03:00 EDT are consecutive slots: nothing happens in between.
    booking = rooms.book_room(make_user(), room, at(date(2027, 3, 14), 1, 30), 2, now=now)
    # Same-zone subtraction is wall-clock; compare real elapsed time in UTC.
    assert booking.end_time.astimezone(UTC) - booking.start_time.astimezone(UTC) == timedelta(
        hours=1
    )
    assert booking.end_time == at(date(2027, 3, 14), 3, 30)


# --- booking rules ---------------------------------------------------------------


@pytest.mark.django_db
def test_book_one_or_two_slots_creates_a_confirmed_booking():
    room, user = make_room(), make_user()
    one = book(room, user, at(TUESDAY, 10))
    two = book(room, user, at(TUESDAY, 11), 2)
    assert (one.status, one.end_time) == ("confirmed", at(TUESDAY, 10, 30))
    assert two.end_time == at(TUESDAY, 12)
    assert one.start_time.tzinfo is not None


@pytest.mark.django_db
def test_two_groups_can_book_the_same_room_at_different_times():
    room = make_room()
    book(room, make_user(), at(TUESDAY, 10))
    book(room, make_user(), at(TUESDAY, 10, 30))
    book(room, make_user(), at(TUESDAY, 14), 2)
    assert RoomBooking.objects.count() == 3


@pytest.mark.django_db
@pytest.mark.parametrize("n", [0, 3, -1, True, "1", 1.5, None])
def test_slot_count_must_be_one_or_two(n):
    room, user = make_room(), make_user()
    rejected(room, user, at(TUESDAY, 10), n, rooms.BAD_SLOT_COUNT)
    assert not RoomBooking.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize("hour,minute", [(10, 15), (10, 1), (10, 45), (7, 30), (22, 0), (23, 0)])
def test_free_form_or_out_of_hours_start_is_not_a_slot(hour, minute):
    room, user = make_room(), make_user()
    rejected(room, user, at(TUESDAY, hour, minute), 1, rooms.NOT_A_SLOT)
    assert not RoomBooking.objects.exists()


@pytest.mark.django_db
def test_a_start_with_seconds_is_not_a_slot():
    room, user = make_room(), make_user()
    rejected(room, user, at(TUESDAY, 10).replace(second=30), 1, rooms.NOT_A_SLOT)


@pytest.mark.django_db
def test_two_slots_may_not_run_past_closing():
    room, user = make_room(), make_user()
    rejected(room, user, at(TUESDAY, 21, 30), 2, rooms.RUNS_PAST_CLOSING)
    assert book(room, user, at(TUESDAY, 21, 30), 1).end_time == at(TUESDAY, 22)


@pytest.mark.django_db
def test_a_slot_after_midnight_is_bookable_on_the_day_it_opened():
    room, user = make_room(make_building(time(7), time(2))), make_user()
    booking = book(room, user, at(date(2027, 1, 13), 1, 30))
    assert booking.end_time == at(date(2027, 1, 13), 2)
    rejected(room, user, at(date(2027, 1, 13), 2), 1, rooms.NOT_A_SLOT)


@pytest.mark.django_db
def test_a_slot_that_has_started_is_rejected():
    room, user = make_room(), make_user()
    rejected(room, user, at(TUESDAY, 10), 1, rooms.SLOT_IN_THE_PAST, now=at(TUESDAY, 10, 10))
    rejected(room, user, at(TUESDAY, 10), 1, rooms.SLOT_IN_THE_PAST, now=at(TUESDAY, 11))


@pytest.mark.django_db
def test_booking_is_allowed_up_to_14_days_ahead_and_not_beyond():
    room, user = make_room(), make_user()
    last_day = date(2027, 1, 25)  # NOW is 2027-01-11
    assert book(room, user, at(last_day, 10)).start_time == at(last_day, 10)
    rejected(room, user, at(date(2027, 1, 26), 10), 1, rooms.SLOT_TOO_FAR_AHEAD)


@pytest.mark.django_db
def test_an_inactive_room_cannot_be_booked():
    room = make_room(is_active=False)
    rejected(room, make_user(), at(TUESDAY, 10), 1, rooms.ROOM_NOT_AVAILABLE)


@pytest.mark.django_db
def test_a_blocked_range_cannot_be_booked_but_the_slot_next_to_it_can():
    room, user = make_room(), make_user()
    RoomBlock.objects.create(
        room=room, start_time=at(TUESDAY, 10), end_time=at(TUESDAY, 11), reason="Repair"
    )
    rejected(room, user, at(TUESDAY, 10), 1, rooms.SLOT_BLOCKED)
    rejected(room, user, at(TUESDAY, 10, 30), 1, rooms.SLOT_BLOCKED)
    rejected(room, user, at(TUESDAY, 9, 30), 2, rooms.SLOT_BLOCKED)  # runs into the block
    assert book(room, user, at(TUESDAY, 11)).start_time == at(TUESDAY, 11)
    assert book(room, user, at(TUESDAY, 9, 30)).end_time == at(TUESDAY, 10)


@pytest.mark.django_db
def test_a_block_on_one_room_does_not_block_another():
    blocked, other = make_room(), make_room()
    RoomBlock.objects.create(
        room=blocked, start_time=at(TUESDAY, 10), end_time=at(TUESDAY, 11), reason="Repair"
    )
    book(other, make_user(), at(TUESDAY, 10))


@pytest.mark.django_db
def test_a_fourth_active_booking_is_rejected():
    room, user = make_room(), make_user()
    for hour in (10, 11, 12):
        book(room, user, at(TUESDAY, hour))
    assert ROOM_MAX_ACTIVE_BOOKINGS == 3
    rejected(room, user, at(TUESDAY, 13), 1, rooms.TOO_MANY_BOOKINGS)
    assert RoomBooking.objects.filter(user=user).count() == 3


@pytest.mark.django_db
def test_ended_and_cancelled_bookings_do_not_count_toward_the_limit():
    room, user = make_room(), make_user()
    for hour in (10, 11, 12):
        booking = book(room, user, at(TUESDAY, hour))
    rooms.cancel_booking(booking, user, now=NOW)
    # One more is allowed now; the three left after it (two live, one new) are the cap.
    book(room, user, at(TUESDAY, 13))
    # An ended booking is not "active": move the clock past the first two.
    later = at(TUESDAY, 11, 45)
    assert book(room, user, at(TUESDAY, 15), now=later).start_time == at(TUESDAY, 15)


@pytest.mark.django_db
def test_the_limit_is_per_student():
    room = make_room()
    first = make_user()
    for hour in (10, 11, 12):
        book(room, first, at(TUESDAY, hour))
    book(room, make_user(), at(TUESDAY, 13))


@pytest.mark.django_db
@pytest.mark.parametrize(
    "start_hour,start_minute,n", [(10, 0, 1), (10, 30, 1), (9, 30, 2), (10, 0, 2)]
)
def test_overlapping_booking_is_rejected_with_the_just_taken_message(start_hour, start_minute, n):
    room = make_room()
    book(room, make_user(), at(TUESDAY, 10), 2)  # 10:00-11:00
    rejected(room, make_user(), at(TUESDAY, start_hour, start_minute), n, rooms.SLOT_TAKEN)
    assert RoomBooking.objects.count() == 1


@pytest.mark.django_db
def test_the_database_constraint_alone_also_answers_with_the_just_taken_message(monkeypatch):
    # With the app-level check switched off, only the exclusion constraint stands in the way.
    room = make_room()
    book(room, make_user(), at(TUESDAY, 10))
    monkeypatch.setattr(rooms, "_slot_is_taken", lambda *args: False)
    rejected(room, make_user(), at(TUESDAY, 10), 1, rooms.SLOT_TAKEN)
    assert RoomBooking.objects.count() == 1


@pytest.mark.django_db
def test_a_failed_booking_does_not_leave_the_connection_unusable():
    room = make_room()
    book(room, make_user(), at(TUESDAY, 10))
    rejected(room, make_user(), at(TUESDAY, 10), 1, rooms.SLOT_TAKEN)
    assert book(room, make_user(), at(TUESDAY, 11)).start_time == at(TUESDAY, 11)


@pytest.mark.django_db
def test_a_naive_start_is_a_programming_error():
    with pytest.raises(ValueError):
        rooms.book_room(make_user(), make_room(), datetime(2027, 1, 12, 10), 1, now=NOW)


@pytest.mark.django_db
def test_a_suspended_student_cannot_book():
    from resources import bans

    user = make_user()
    bans.ban_user(user, by=make_user(is_staff=True), reason="test")
    rejected(make_room(), user, at(TUESDAY, 10), 1, rooms.SUSPENDED_CANNOT_BOOK)


@pytest.mark.django_db(transaction=True)
def test_two_simultaneous_requests_for_one_slot_cannot_both_win():
    room = make_room()
    users = [make_user(), make_user()]
    barrier = threading.Barrier(2)
    outcomes = []

    def attempt(user):
        try:
            barrier.wait(timeout=10)
            rooms.book_room(user, room, at(TUESDAY, 10), 1, now=NOW)
            outcomes.append("booked")
        except ValidationError as error:
            outcomes.append(error.messages[0])
        finally:
            connection.close()

    threads = [threading.Thread(target=attempt, args=(user,)) for user in users]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert sorted(outcomes) == sorted(["booked", rooms.SLOT_TAKEN])
    assert RoomBooking.objects.filter(status="confirmed").count() == 1


@pytest.mark.django_db(transaction=True)
def test_two_simultaneous_requests_by_one_student_cannot_pass_the_limit():
    user = make_user()
    room = make_room()
    for hour in (10, 11):
        book(room, user, at(TUESDAY, hour))
    barrier = threading.Barrier(2)
    outcomes = []

    def attempt(hour):
        try:
            barrier.wait(timeout=10)
            rooms.book_room(user, room, at(TUESDAY, hour), 1, now=NOW)
            outcomes.append("booked")
        except ValidationError as error:
            outcomes.append(error.messages[0])
        finally:
            connection.close()

    threads = [threading.Thread(target=attempt, args=(hour,)) for hour in (13, 14)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert sorted(outcomes) == sorted(["booked", rooms.TOO_MANY_BOOKINGS])


# --- cancelling ------------------------------------------------------------------


@pytest.mark.django_db
def test_cancelling_frees_the_slot_at_once():
    room, owner = make_room(), make_user()
    booking = book(room, owner, at(TUESDAY, 10))
    rejected(room, make_user(), at(TUESDAY, 10), 1, rooms.SLOT_TAKEN)
    cancelled = rooms.cancel_booking(booking, owner, now=NOW)
    assert (cancelled.status, cancelled.cancel_reason) == ("cancelled", "")
    assert book(room, make_user(), at(TUESDAY, 10)).status == "confirmed"


@pytest.mark.django_db
def test_another_student_cannot_cancel_a_booking():
    booking = book(make_room(), make_user(), at(TUESDAY, 10))
    with pytest.raises(ValidationError) as caught:
        rooms.cancel_booking(booking, make_user(), "no reason", now=NOW)
    assert caught.value.messages == [rooms.CANNOT_CANCEL_BOOKING]
    booking.refresh_from_db()
    assert booking.status == "confirmed"


@pytest.mark.django_db
def test_staff_cancel_needs_a_reason_and_records_it():
    booking = book(make_room(), make_user(), at(TUESDAY, 10))
    staff = make_user(is_staff=True)
    with pytest.raises(ValidationError) as caught:
        rooms.cancel_booking(booking, staff, "  ", now=NOW)
    assert caught.value.messages == [rooms.STAFF_CANCEL_NEEDS_REASON]
    cancelled = rooms.cancel_booking(booking, staff, "Water leak", now=NOW)
    assert (cancelled.status, cancelled.cancel_reason) == ("cancelled", "Water leak")


@pytest.mark.django_db
def test_cancelling_twice_or_after_the_end_is_refused():
    owner = make_user()
    booking = book(make_room(), owner, at(TUESDAY, 10))
    with pytest.raises(ValidationError) as ended:
        rooms.cancel_booking(booking, owner, now=at(TUESDAY, 11))
    assert ended.value.messages == [rooms.BOOKING_ALREADY_ENDED]
    rooms.cancel_booking(booking, owner, now=NOW)
    with pytest.raises(ValidationError) as again:
        rooms.cancel_booking(booking, owner, now=NOW)
    assert again.value.messages == [rooms.BOOKING_NOT_CONFIRMED]


# --- open_rooms ------------------------------------------------------------------


def states(availability):
    return {slot.start: slot.state for slot in availability.slots}


@pytest.mark.django_db
def test_open_rooms_excludes_booked_and_blocked_slots_from_the_free_ones():
    building = make_building()
    room = make_room(building)
    other = make_room(building)
    mine = make_user()
    book(room, make_user(), at(TUESDAY, 10), 2)
    book(room, mine, at(TUESDAY, 12))
    RoomBlock.objects.create(
        room=room, start_time=at(TUESDAY, 14), end_time=at(TUESDAY, 15), reason="Repair"
    )
    day = rooms.open_rooms(building, TUESDAY, user=mine, now=NOW)

    by_room = {a.room.pk: a for a in day.rooms}
    got = states(by_room[room.pk])
    assert got[at(TUESDAY, 10)] == got[at(TUESDAY, 10, 30)] == SlotState.TAKEN
    assert got[at(TUESDAY, 12)] == SlotState.MINE
    assert got[at(TUESDAY, 14)] == got[at(TUESDAY, 14, 30)] == SlotState.BLOCKED
    assert got[at(TUESDAY, 11)] == got[at(TUESDAY, 15)] == SlotState.FREE
    free = {slot.start for slot in by_room[room.pk].free_slots}
    assert not free & {at(TUESDAY, 10), at(TUESDAY, 12), at(TUESDAY, 14)}
    assert len(by_room[other.pk].free_slots) == 28


@pytest.mark.django_db
def test_open_rooms_marks_started_slots_past_and_skips_cancelled_bookings():
    building = make_building()
    room, owner = make_room(building), make_user()
    booking = book(room, owner, at(TUESDAY, 10))
    rooms.cancel_booking(booking, owner, now=NOW)
    day = rooms.open_rooms(building, TUESDAY, now=at(TUESDAY, 9, 15))
    got = states(day.rooms[0])
    assert got[at(TUESDAY, 8, 30)] == SlotState.PAST
    assert got[at(TUESDAY, 9)] == SlotState.PAST
    assert got[at(TUESDAY, 9, 30)] == SlotState.FREE
    assert got[at(TUESDAY, 10)] == SlotState.FREE


@pytest.mark.django_db
def test_open_rooms_lists_only_active_rooms_of_that_building():
    building = make_building()
    active = make_room(building)
    make_room(building, is_active=False)
    make_room()
    assert [a.room for a in rooms.open_rooms(building, TUESDAY, now=NOW).rooms] == [active]


@pytest.mark.django_db
def test_open_rooms_on_a_closed_day_lists_rooms_without_slots():
    building = make_building(None, None)
    add_window(building, "weekday", time(8), time(17))
    room = make_room(building)
    day = rooms.open_rooms(building, date(2027, 1, 16), now=NOW)
    assert [(a.room, a.slots) for a in day.rooms] == [(room, [])]


@pytest.mark.django_db
def test_open_rooms_query_count_does_not_grow_with_the_number_of_rooms():
    building = make_building()
    user = make_user()
    # Both measurements include a booked session, which costs a fixed two more queries.
    book(make_room(building), make_user(), at(TUESDAY, 15))
    with CaptureQueriesContext(connection) as few:
        rooms.open_rooms(building, TUESDAY, user=user, now=NOW)
    for _ in range(9):
        room = make_room(building)
        book(room, make_user(), at(TUESDAY, 10))
    with CaptureQueriesContext(connection) as many:
        rooms.open_rooms(building, TUESDAY, user=user, now=NOW)
    assert len(many) == len(few)


@pytest.mark.django_db
def test_upcoming_bookings_are_confirmed_unended_and_soonest_first():
    user, room = make_user(), make_room()
    later = book(room, user, at(TUESDAY, 15))
    sooner = book(room, user, at(TUESDAY, 10))
    gone = book(room, user, at(TUESDAY, 12))
    rooms.cancel_booking(gone, user, now=NOW)
    book(room, make_user(), at(TUESDAY, 16))
    assert list(rooms.upcoming_bookings(user, now=NOW)) == [sooner, later]
    assert list(rooms.upcoming_bookings(user, now=at(TUESDAY, 10, 45))) == [later]


def test_bookable_days_are_today_through_fourteen_days_ahead():
    days = rooms.bookable_days(NOW)
    assert (days[0], days[-1], len(days)) == (date(2027, 1, 11), date(2027, 1, 25), 15)


# --- staff cancel in the admin ---------------------------------------------------


def soon_booking(owner):
    """A booking a day from the real clock: the admin form judges "has it ended" by it."""
    start = timezone.now() + timedelta(days=1)
    return RoomBooking.objects.create(
        room=make_room(), user=owner, start_time=start, end_time=start + timedelta(minutes=30)
    )


@pytest.mark.django_db
def test_staff_can_cancel_a_booking_in_the_admin_only_with_a_reason(client):
    from django.contrib.auth.models import Permission
    from django.urls import reverse

    booking = soon_booking(make_user())
    staff = make_user(is_staff=True)
    staff.user_permissions.set(
        Permission.objects.filter(codename__in=["view_roombooking", "change_roombooking"])
    )
    client.force_login(staff)
    url = reverse("admin:resources_roombooking_change", args=[booking.pk])

    response = client.post(url, {"status": "cancelled", "cancel_reason": " "})
    assert response.status_code == 200  # the form is shown again with the error
    booking.refresh_from_db()
    assert booking.status == "confirmed"

    response = client.post(url, {"status": "cancelled", "cancel_reason": "Water leak"})
    assert response.status_code == 302
    booking.refresh_from_db()
    assert (booking.status, booking.cancel_reason) == ("cancelled", "Water leak")


@pytest.mark.django_db
def test_a_cancelled_booking_cannot_be_confirmed_again_in_the_admin(client):
    from django.urls import reverse

    owner = make_user()
    booking = soon_booking(owner)
    rooms.cancel_booking(booking, owner)
    client.force_login(User.objects.create_superuser("root", "r@charlotte.edu", "pw"))
    url = reverse("admin:resources_roombooking_change", args=[booking.pk])
    client.post(url, {"status": "confirmed", "cancel_reason": ""})
    booking.refresh_from_db()
    assert booking.status == "cancelled"


# --- notifications and reminders -------------------------------------------------


def notes(user, kind):
    return list(Notification.objects.filter(user=user, type=kind))


@pytest.mark.django_db
def test_a_confirmed_booking_notifies_the_student_once():
    user, room = make_user(), make_room()
    book(room, user, at(TUESDAY, 10))
    [note] = notes(user, "room_booked")
    assert room.name in note.message and room.building.name in note.message
    assert "10:00 AM to 10:30 AM" in note.message
    assert note.link_url == f"/buildings/{room.building_id}/"
    assert Notification.objects.filter(user=user).count() == 1


@pytest.mark.django_db
def test_a_rejected_booking_sends_no_notification():
    user, room = make_user(), make_room(is_active=False)
    with pytest.raises(ValidationError):
        book(room, user, at(TUESDAY, 10))
    assert not Notification.objects.exists()


@pytest.mark.django_db
def test_staff_cancelling_notifies_the_student_with_the_reason():
    owner = make_user()
    booking = book(make_room(), owner, at(TUESDAY, 10))
    rooms.cancel_booking(booking, make_user(is_staff=True), "Water leak", now=NOW)
    [note] = notes(owner, "room_cancelled")
    assert "Water leak" in note.message and "cancelled" in note.message


@pytest.mark.django_db
def test_cancelling_your_own_booking_sends_no_cancellation_notice():
    owner = make_user()
    booking = book(make_room(), owner, at(TUESDAY, 10))
    rooms.cancel_booking(booking, owner, now=NOW)
    assert notes(owner, "room_cancelled") == []


@pytest.mark.django_db
def test_reminder_goes_out_once_thirty_minutes_before_the_start():
    # A booking with no session (made before bookings had one); a session is reminded elsewhere.
    owner, room = make_user(), make_room()
    legacy_book(room, owner, at(TUESDAY, 10))
    assert rooms.send_room_reminders(now=at(TUESDAY, 9, 20)) == 0  # 40 minutes out
    assert rooms.send_room_reminders(now=at(TUESDAY, 9, 30)) == 1  # exactly 30 minutes out
    assert len(notes(owner, "room_reminder")) == 1
    # A second run, and a later one still inside the window, send nothing more.
    assert rooms.send_room_reminders(now=at(TUESDAY, 9, 30)) == 0
    assert rooms.send_room_reminders(now=at(TUESDAY, 9, 45)) == 0
    assert len(notes(owner, "room_reminder")) == 1


@pytest.mark.django_db
def test_reminder_skips_cancelled_and_started_bookings():
    owner, room = make_user(), make_room()
    cancelled = legacy_book(room, owner, at(TUESDAY, 10))
    rooms.cancel_booking(cancelled, owner, now=NOW)
    legacy_book(room, owner, at(TUESDAY, 11))
    assert rooms.send_room_reminders(now=at(TUESDAY, 9, 45)) == 0  # cancelled one only in window
    assert rooms.send_room_reminders(now=at(TUESDAY, 11, 5)) == 0  # already started
    assert notes(owner, "room_reminder") == []


@pytest.mark.django_db
def test_the_reminder_command_runs_through_the_scheduled_jobs_list():
    from resources.management.commands import run_scheduled_jobs

    assert "send_room_reminders" in run_scheduled_jobs.JOBS
    assert "send_room_reminders" not in run_scheduled_jobs.EMAIL_JOBS
    call_command("send_room_reminders", stdout=StringIO())


# --- attaching a study session ---------------------------------------------------
# A booking made now already has its session. attach_session is for bookings made before that
# (no session yet), so these build such a booking directly.


def legacy_book(room, owner, start, n=1, now=NOW):
    return RoomBooking.objects.create(
        room=room, user=owner, start_time=start, end_time=start + n * rooms.SLOT_LENGTH
    )


def make_session(host, start=None, end=None, **overrides):
    fields = {
        "title": "Calc review",
        "created_by": host,
        "event_type": Event.EventType.STUDY_GROUP,
        "start_time": start or at(TUESDAY, 10),
        "end_time": end or at(TUESDAY, 11),
    }
    fields.update(overrides)
    return Event.objects.create(**fields)


@pytest.mark.django_db
def test_attaching_a_session_makes_the_room_its_location():
    owner, room = make_user(), make_room(floor="2", name="Study 4")
    booking = legacy_book(room, owner, at(TUESDAY, 10), 2)
    session = make_session(owner)
    attached = rooms.attach_session(owner, booking, session, now=NOW)
    session.refresh_from_db()
    assert attached.event == session
    assert (session.building, session.location_detail) == (room.building, "Study 4, floor 2")


@pytest.mark.django_db
def test_a_room_without_a_floor_shows_just_its_name():
    owner, room = make_user(), make_room(floor="", name="Pod A")
    booking = legacy_book(room, owner, at(TUESDAY, 10), 2)
    session = make_session(owner)
    rooms.attach_session(owner, booking, session, now=NOW)
    session.refresh_from_db()
    assert session.location_detail == "Pod A"


@pytest.mark.django_db
def test_only_the_booking_owner_can_attach_a_session():
    owner, other = make_user(), make_user()
    booking = legacy_book(make_room(), owner, at(TUESDAY, 10), 2)
    with pytest.raises(ValidationError) as caught:
        rooms.attach_session(other, booking, make_session(other), now=NOW)
    assert caught.value.messages == [rooms.NOT_YOUR_BOOKING]
    booking.refresh_from_db()
    assert booking.event is None


@pytest.mark.django_db
def test_you_cannot_put_someone_elses_session_or_a_club_event_in_your_room():
    owner, host = make_user(), make_user()
    booking = legacy_book(make_room(), owner, at(TUESDAY, 10), 2)
    with pytest.raises(ValidationError) as caught:
        rooms.attach_session(owner, booking, make_session(host), now=NOW)
    assert caught.value.messages == [rooms.NOT_YOUR_SESSION]
    club = Club.objects.create(name="Chess", description="x", status="approved")
    with pytest.raises(ValidationError) as club_error:
        rooms.attach_session(owner, booking, make_session(owner, club=club), now=NOW)
    assert club_error.value.messages == [rooms.NOT_YOUR_SESSION]


@pytest.mark.django_db
def test_a_booking_carries_at_most_one_session():
    owner = make_user()
    booking = legacy_book(make_room(), owner, at(TUESDAY, 10), 2)
    rooms.attach_session(owner, booking, make_session(owner), now=NOW)
    second = make_session(owner, title="Another")
    with pytest.raises(ValidationError) as caught:
        rooms.attach_session(owner, booking, second, now=NOW)
    assert caught.value.messages == [rooms.BOOKING_HAS_SESSION]


@pytest.mark.django_db
def test_a_session_sits_in_one_booking_only():
    owner, room = make_user(), make_room()
    first = legacy_book(room, owner, at(TUESDAY, 10), 2)
    second = legacy_book(room, owner, at(TUESDAY, 14), 2)
    session = make_session(owner)
    rooms.attach_session(owner, first, session, now=NOW)
    # Same session, second booking: it cannot be in two rooms.
    session.start_time, session.end_time = at(TUESDAY, 14), at(TUESDAY, 15)
    session.save()
    with pytest.raises(ValidationError) as caught:
        rooms.attach_session(owner, second, session, now=NOW)
    assert caught.value.messages == [rooms.SESSION_HAS_ROOM]


@pytest.mark.django_db
def test_a_session_must_fit_inside_the_booked_time():
    owner = make_user()
    booking = legacy_book(make_room(), owner, at(TUESDAY, 10), 2)
    for start, end in [
        (at(TUESDAY, 9, 30), at(TUESDAY, 10, 30)),
        (at(TUESDAY, 10), at(TUESDAY, 11, 30)),
    ]:
        with pytest.raises(ValidationError) as caught:
            rooms.attach_session(owner, booking, make_session(owner, start, end), now=NOW)
        assert caught.value.messages == [rooms.SESSION_OUTSIDE_BOOKING]


@pytest.mark.django_db
def test_a_cancelled_booking_or_a_cancelled_session_cannot_be_attached():
    owner = make_user()
    booking = legacy_book(make_room(), owner, at(TUESDAY, 10), 2)
    cancelled_session = make_session(owner, status=Event.Status.CANCELLED)
    with pytest.raises(ValidationError) as caught:
        rooms.attach_session(owner, booking, cancelled_session, now=NOW)
    assert caught.value.messages == [rooms.SESSION_NOT_ACTIVE]
    rooms.cancel_booking(booking, owner, now=NOW)
    with pytest.raises(ValidationError) as gone:
        rooms.attach_session(owner, booking, make_session(owner), now=NOW)
    assert gone.value.messages == [rooms.BOOKING_NOT_ACTIVE]


@pytest.mark.django_db
def test_cancelling_the_booking_cancels_the_session_and_tells_its_registrants():
    owner, friend = make_user(), make_user()
    booking = legacy_book(make_room(), owner, at(TUESDAY, 10), 2)
    session = make_session(owner)
    rooms.attach_session(owner, booking, session, now=NOW)
    EventRegistration.objects.create(user=friend, event=session)
    rooms.cancel_booking(booking, make_user(is_staff=True), "Water leak", now=NOW)
    session.refresh_from_db()
    assert session.status == Event.Status.CANCELLED
    [note] = notes(friend, "event_cancelled")
    assert "Calc review" in note.message and "room booking was cancelled" in note.message
    assert len(notes(owner, "room_cancelled")) == 1


@pytest.mark.django_db
def test_cancelling_a_booking_without_a_session_touches_no_event():
    owner = make_user()
    booking = legacy_book(make_room(), owner, at(TUESDAY, 10), 2)
    other = make_session(owner)  # a session that was never attached stays active
    rooms.cancel_booking(booking, owner, now=NOW)
    other.refresh_from_db()
    assert other.status == Event.Status.ACTIVE


@pytest.mark.django_db
def test_cancelling_the_session_frees_the_slot():
    owner = make_user()
    booking = legacy_book(make_room(), owner, at(TUESDAY, 10), 2)
    first = make_session(owner)
    rooms.attach_session(owner, booking, first, now=NOW)
    events.cancel_event(actor=owner, event=first)
    booking.refresh_from_db()
    assert booking.status == "cancelled"
    book(booking.room, make_user(), at(TUESDAY, 10), 2)


@pytest.mark.django_db
def test_studying_now_count_ignores_booked_rooms():
    owner, room = make_user(), make_room()
    booking = legacy_book(room, owner, at(TUESDAY, 10), 2)
    assert events.session_counts_for_building(room.building) == {"studying_now": 0, "coming_up": 0}
    session = make_session(owner)
    rooms.attach_session(owner, booking, session, now=NOW)
    # The session has no registrants, so the booking alone adds nobody to the count.
    assert events.session_counts_for_building(room.building)["studying_now"] == 0

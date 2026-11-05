"""Phase 16 v2, step 6: staff blocks over bookings, and the booking admin."""

import itertools
from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from resources import bans, rooms
from resources.accounts import mark_email_confirmed
from resources.events import register_for_event
from resources.models import (
    Building,
    Event,
    EventRegistration,
    Notification,
    RoomBlock,
    StudyRoom,
)

EASTERN = ZoneInfo("America/New_York")
User = get_user_model()
_n = itertools.count(1)


def tomorrow_at(hour, minute=0):
    day = timezone.now().astimezone(EASTERN).date() + timedelta(days=1)
    return datetime.combine(day, time(hour, minute), tzinfo=EASTERN)


def person(**kw):
    u = User.objects.create_user(username=f"t{next(_n)}", password="pw", **kw)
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
        typical_open_time=time(0),
        typical_close_time=time(0),
    )


def room(building):
    return StudyRoom.objects.create(building=building, name=f"Pod {next(_n)}", capacity=6)


@pytest.fixture
def staff(db):
    return User.objects.create_superuser("staffer", "s@charlotte.edu", "pw")


# --- a block over bookings --------------------------------------------------------------


@pytest.mark.django_db
def test_a_block_cancels_overlapping_bookings_and_sessions_and_tells_everyone_why(building, staff):
    r, host, guest = room(building), person(), person()
    hit = rooms.book_room(host, r, tomorrow_at(10), 2, title="Doomed")
    register_for_event(user=guest, event=hit.event)
    clear = rooms.book_room(person(), r, tomorrow_at(15), 2)
    block = RoomBlock.objects.create(
        room=r, start_time=tomorrow_at(10, 30), end_time=tomorrow_at(12), reason="Pipe burst"
    )
    assert rooms.apply_block(block, staff) == 1
    hit.refresh_from_db()
    clear.refresh_from_db()
    assert (hit.status, clear.status) == ("cancelled", "confirmed")
    assert Event.objects.get(pk=hit.event_id).status == "cancelled"
    [host_note] = Notification.objects.filter(user=host, type="room_cancelled")
    assert "Pipe burst" in host_note.message
    [guest_note] = Notification.objects.filter(user=guest, type="event_cancelled")
    assert "Pipe burst" in guest_note.message and "Doomed" in guest_note.message


@pytest.mark.django_db
def test_a_block_leaves_other_rooms_and_adjacent_bookings_alone(building, staff):
    a, b = room(building), room(building)
    other_room = rooms.book_room(person(), b, tomorrow_at(10), 2)
    before = rooms.book_room(
        person(), a, tomorrow_at(9), 2
    )  # 9:00-10:00, ends where the block starts
    block = RoomBlock.objects.create(
        room=a, start_time=tomorrow_at(10), end_time=tomorrow_at(11), reason="x"
    )
    assert rooms.apply_block(block, staff) == 0
    other_room.refresh_from_db()
    before.refresh_from_db()
    assert (other_room.status, before.status) == ("confirmed", "confirmed")


@pytest.mark.django_db
def test_the_slot_is_blocked_after_the_bookings_are_cancelled(building, staff):
    r = room(building)
    rooms.book_room(person(), r, tomorrow_at(10), 2)
    block = RoomBlock.objects.create(
        room=r, start_time=tomorrow_at(10), end_time=tomorrow_at(11), reason="x"
    )
    rooms.apply_block(block, staff)
    with pytest.raises(ValidationError) as caught:
        rooms.book_room(person(), r, tomorrow_at(10), 1)
    assert caught.value.messages == [rooms.SLOT_BLOCKED]


@pytest.mark.django_db
def test_saving_a_block_in_the_admin_cancels_the_bookings_and_says_so(building, staff):
    r, host = room(building), person()
    booking = rooms.book_room(host, r, tomorrow_at(10), 2)
    client = Client()
    client.force_login(staff)
    start, end = tomorrow_at(10), tomorrow_at(12)
    response = client.post(
        reverse("admin:resources_roomblock_add"),
        {
            "room": r.pk,
            "start_time_0": start.strftime("%Y-%m-%d"),
            "start_time_1": "10:00:00",
            "end_time_0": end.strftime("%Y-%m-%d"),
            "end_time_1": "12:00:00",
            "reason": "Carpet cleaning",
        },
        follow=True,
    )
    booking.refresh_from_db()
    assert booking.status == "cancelled"
    assert "1 booking(s) in this range were cancelled" in response.content.decode()
    assert "Carpet cleaning" in Notification.objects.get(user=host, type="room_cancelled").message


# --- the booking admin --------------------------------------------------------------


@pytest.mark.django_db
def test_the_booking_admin_shows_booking_host_session_link_and_registered_count(building, staff):
    r, host, guest = room(building), person(), person()
    booking = rooms.book_room(host, r, tomorrow_at(10), 2, title="Visible in admin")
    register_for_event(user=guest, event=booking.event)
    client = Client()
    client.force_login(staff)
    html = client.get(reverse("admin:resources_roombooking_changelist")).content.decode()
    assert host.username in html and "Visible in admin" in html
    assert reverse("admin:resources_event_change", args=[booking.event_id]) in html
    row = html.split("Visible in admin")[1].split("</tr>")[0]
    assert ">2<" in row  # host and guest are registered


@pytest.mark.django_db
def test_staff_reassign_the_host_and_both_people_are_told(building, staff):
    r, host, new = room(building), person(), person()
    booking = rooms.book_room(host, r, tomorrow_at(10), 2, title="Handed over")
    client = Client()
    client.force_login(staff)
    url = reverse("admin:resources_roombooking_change", args=[booking.pk])
    response = client.post(url, {"status": "confirmed", "cancel_reason": "", "host": new.pk})
    assert response.status_code == 302
    booking.refresh_from_db()
    event = Event.objects.get(pk=booking.event_id)
    assert (booking.user, event.created_by) == (new, new)
    assert EventRegistration.objects.get(event=event, user=new).status == "registered"
    assert "now the host" in Notification.objects.get(user=new, type="room_host").message
    assert (
        "Staff made someone else" in Notification.objects.get(user=host, type="room_host").message
    )


@pytest.mark.django_db
def test_staff_cannot_hand_a_session_to_a_suspended_student(building, staff):
    r, host, banned = room(building), person(), person()
    booking = rooms.book_room(host, r, tomorrow_at(10), 2)
    bans.ban_user(banned, by=staff, reason="x")
    client = Client()
    client.force_login(staff)
    url = reverse("admin:resources_roombooking_change", args=[booking.pk])
    response = client.post(url, {"status": "confirmed", "cancel_reason": "", "host": banned.pk})
    assert response.status_code == 200 and "suspended" in response.content.decode()
    booking.refresh_from_db()
    assert booking.user == host


@pytest.mark.django_db
def test_a_full_session_refuses_a_new_host_who_is_not_in_it(building, staff):
    r = StudyRoom.objects.create(building=building, name="Tiny", capacity=1)
    host, new = person(), person()
    booking = rooms.book_room(host, r, tomorrow_at(10), 2)
    with pytest.raises(ValidationError):
        rooms.reassign_host(booking, new, staff)
    booking.refresh_from_db()
    assert booking.user == host


@pytest.mark.django_db
def test_only_staff_can_reassign(building):
    r, host, new = room(building), person(), person()
    booking = rooms.book_room(host, r, tomorrow_at(10), 2)
    with pytest.raises(ValidationError):
        rooms.reassign_host(booking, new, host)


@pytest.mark.django_db
def test_staff_cancelling_the_session_in_the_event_admin_frees_the_slot(building, staff):
    r, host = room(building), person()
    booking = rooms.book_room(host, r, tomorrow_at(10), 2)
    client = Client()
    client.force_login(staff)
    event = booking.event
    url = reverse("admin:resources_event_change", args=[event.pk])
    page = client.get(url).content.decode()
    assert page
    fields = {
        "title": event.title,
        "description": "",
        "event_type": "study_group",
        "building": event.building_id,
        "location_detail": event.location_detail,
        "start_time_0": event.start_time.astimezone(EASTERN).strftime("%Y-%m-%d"),
        "start_time_1": event.start_time.astimezone(EASTERN).strftime("%H:%M:%S"),
        "end_time_0": event.end_time.astimezone(EASTERN).strftime("%Y-%m-%d"),
        "end_time_1": event.end_time.astimezone(EASTERN).strftime("%H:%M:%S"),
        "capacity": event.capacity,
        "waitlist_cap": 0,
        "status": "cancelled",
        "meeting_mode": "in_person",
        "visibility": "open",
        "course_tag": "",
        "external_link": "",
        "created_by": host.pk,
    }
    response = client.post(url, fields)
    assert response.status_code == 302, response.content.decode()[:500]
    booking.refresh_from_db()
    assert booking.status == "cancelled"
    assert rooms.book_room(person(), r, tomorrow_at(10), 2)


@pytest.mark.django_db
def test_the_service_itself_refuses_a_suspended_or_inactive_new_host(building, staff):
    r, host, banned, inactive = room(building), person(), person(), person()
    booking = rooms.book_room(host, r, tomorrow_at(10), 2)
    bans.ban_user(banned, by=staff, reason="x")
    inactive.is_active = False
    inactive.save()
    for candidate in (banned, inactive):
        with pytest.raises(ValidationError):
            rooms.reassign_host(booking, candidate, staff)
    booking.refresh_from_db()
    assert booking.user == host

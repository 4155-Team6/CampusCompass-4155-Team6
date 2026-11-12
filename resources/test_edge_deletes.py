"""Deleting a user, or a room session, in the admin (final edge-case audit, F4 and F5).

F4: the booking admin refuses deletes (bookings are cancelled, not deleted, so students are told), and
Django counted that as "no permission" for the cascade, so no user who ever booked a room could be
deleted, even by a superuser (a bare 403). Deleting a user now works and does the right thing first:
the sessions they host go to the next member or free the room, and their other registrations are
cancelled the normal way (so a waitlisted person moves up).
F5: deleting a room session's Event left its booking confirmed with no session.
"""

import itertools
from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from resources import rooms
from resources.accounts import mark_email_confirmed
from resources.events import register_for_event
from resources.models import (
    Building,
    Event,
    EventRegistration,
    Notification,
    RoomBooking,
    StudyRoom,
)

User = get_user_model()
EASTERN = ZoneInfo("America/New_York")
_n = itertools.count(1)


def person(**kw):
    u = User.objects.create_user(username=f"del{next(_n)}", password="pw", **kw)
    mark_email_confirmed(u)
    return u


def admin_client(user):
    c = Client(raise_request_exception=False)
    c.force_login(user)
    return c


@pytest.fixture
def superuser(db):
    return User.objects.create_superuser(f"root{next(_n)}", "r@charlotte.edu", "pw")


@pytest.fixture
def staff_with_delete_permissions(db):
    """Staff who are not superusers but may delete anything in the admin (every delete permission)."""
    staff = person(is_staff=True)
    staff.user_permissions.set(
        Permission.objects.filter(codename__startswith="delete_")
        | Permission.objects.filter(codename__in=["view_user", "change_user"])
    )
    return staff


def tomorrow_at(hour, days=1):
    day = timezone.now().astimezone(EASTERN).date() + timedelta(days=days)
    return datetime.combine(day, time(hour), tzinfo=EASTERN)


@pytest.fixture
def room(db):
    building = Building.objects.create(
        name=f"Del Hall {next(_n)}",
        campus_number="1",
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
        building_type="academic",
        typical_open_time=time(0),
        typical_close_time=time(0),
    )
    return StudyRoom.objects.create(building=building, name="Pod", capacity=4)


@pytest.fixture(autouse=True)
def quiet_email(settings):
    settings.EMAIL_IN_BACKGROUND = False


def delete_user_in_admin(client, user):
    page = client.get(reverse("admin:auth_user_delete", args=[user.pk]))
    assert page.status_code == 200
    return client.post(reverse("admin:auth_user_delete", args=[user.pk]), {"post": "yes"})


# --- F4 -----------------------------------------------------------------------------------


@pytest.mark.django_db
def test_a_superuser_can_delete_a_user_who_hosts_a_room_session_and_it_goes_to_the_next_member(
    superuser, room
):
    host, first, second = person(), person(), person()
    booking = rooms.book_room(host, room, tomorrow_at(10), 2, title="Calc")
    register_for_event(user=first, event=booking.event)
    register_for_event(user=second, event=booking.event)
    response = delete_user_in_admin(admin_client(superuser), host)
    assert response.status_code == 302
    assert not User.objects.filter(pk=host.pk).exists()
    booking.refresh_from_db()
    assert (booking.status, booking.user) == ("confirmed", first)
    assert Event.objects.get(pk=booking.event_id).created_by == first
    assert Notification.objects.filter(user=first, type="room_host").count() == 1


@pytest.mark.django_db
def test_deleting_a_host_with_nobody_else_frees_the_slot(superuser, room):
    host = person()
    rooms.book_room(host, room, tomorrow_at(10), 2)
    assert delete_user_in_admin(admin_client(superuser), host).status_code == 302
    assert not RoomBooking.objects.filter(room=room, status="confirmed").exists()
    assert rooms.book_room(person(), room, tomorrow_at(10), 2).status == "confirmed"


@pytest.mark.django_db
def test_a_user_with_only_past_or_cancelled_bookings_can_be_deleted(superuser, room):
    user = person()
    booking = rooms.book_room(user, room, tomorrow_at(10), 1)
    rooms.cancel_booking(booking, user)
    RoomBooking.objects.create(
        room=room,
        user=user,
        start_time=timezone.now() - timedelta(days=3),
        end_time=timezone.now() - timedelta(days=3) + timedelta(minutes=30),
    )
    assert delete_user_in_admin(admin_client(superuser), user).status_code == 302
    assert not User.objects.filter(pk=user.pk).exists()
    assert not RoomBooking.objects.filter(user_id=user.pk).exists()


@pytest.mark.django_db
def test_staff_with_delete_permission_can_do_it_too(staff_with_delete_permissions, room):
    host, member = person(), person()
    booking = rooms.book_room(host, room, tomorrow_at(10), 2)
    register_for_event(user=member, event=booking.event)
    response = delete_user_in_admin(admin_client(staff_with_delete_permissions), host)
    assert response.status_code == 302 and not User.objects.filter(pk=host.pk).exists()
    booking.refresh_from_db()
    assert booking.user == member


@pytest.mark.django_db
def test_staff_without_the_user_delete_permission_still_cannot(room):
    staff = person(is_staff=True)
    staff.user_permissions.set(Permission.objects.filter(codename__in=["view_user", "change_user"]))
    victim = person()
    rooms.book_room(victim, room, tomorrow_at(10), 1)
    response = admin_client(staff).post(
        reverse("admin:auth_user_delete", args=[victim.pk]), {"post": "yes"}
    )
    assert response.status_code == 403 and User.objects.filter(pk=victim.pk).exists()


@pytest.mark.django_db
def test_bulk_delete_of_users_hands_over_every_hosted_session(superuser, room):
    host_a, host_b, member = person(), person(), person()
    first = rooms.book_room(host_a, room, tomorrow_at(10), 1)
    second = rooms.book_room(host_b, room, tomorrow_at(12), 1)
    register_for_event(user=member, event=first.event)
    client = admin_client(superuser)
    data = {
        "action": "delete_selected",
        "_selected_action": [host_a.pk, host_b.pk],
        "post": "yes",
    }
    response = client.post(reverse("admin:auth_user_changelist"), data)
    assert response.status_code == 302
    assert not User.objects.filter(pk__in=[host_a.pk, host_b.pk]).exists()
    first.refresh_from_db()
    assert first.user == member and first.status == "confirmed"
    assert (
        not RoomBooking.objects.filter(pk=second.pk).exists()
        or RoomBooking.objects.get(pk=second.pk).status == "cancelled"
    )


@pytest.mark.django_db
def test_their_other_registrations_are_cancelled_so_the_waitlist_moves_up(superuser, room):
    host, joiner, waiting = person(), person(), person()
    start = timezone.now() + timedelta(days=2)
    building = room.building
    event = Event.objects.create(
        title="Small group",
        created_by=host,
        event_type="study_group",
        building=building,
        start_time=start,
        end_time=start + timedelta(hours=1),
        capacity=1,
        waitlist_cap=2,
    )
    register_for_event(user=joiner, event=event)
    register_for_event(user=waiting, event=event)
    assert EventRegistration.objects.get(user=waiting, event=event).status == "waitlisted"
    assert delete_user_in_admin(admin_client(superuser), joiner).status_code == 302
    assert EventRegistration.objects.get(user=waiting, event=event).status == "registered"
    assert Notification.objects.filter(user=waiting, type="waitlist").count() == 1


@pytest.mark.django_db
def test_the_booking_admin_itself_still_refuses_deletes(superuser, room):
    booking = rooms.book_room(person(), room, tomorrow_at(10), 1)
    client = admin_client(superuser)
    assert (
        client.get(reverse("admin:resources_roombooking_delete", args=[booking.pk])).status_code
        == 403
    )
    client.post(
        reverse("admin:resources_roombooking_changelist"),
        {"action": "delete_selected", "_selected_action": [booking.pk], "post": "yes"},
    )
    assert RoomBooking.objects.filter(pk=booking.pk).exists()


@pytest.mark.django_db
def test_the_confirmation_page_for_a_user_with_bookings_shows_no_permission_problem(
    superuser, room
):
    user = person()
    rooms.book_room(user, room, tomorrow_at(10), 1)
    html = (
        admin_client(superuser)
        .get(reverse("admin:auth_user_delete", args=[user.pk]))
        .content.decode()
    )
    assert 'name="post"' in html  # the confirm button is offered
    assert "doesn&#x27;t have permission" not in html and "doesn't have permission" not in html


def small_event(host, room, *, hours_from_now, status="active"):
    start = timezone.now() + timedelta(hours=hours_from_now)
    return Event.objects.create(
        title="Small group",
        created_by=host,
        event_type="study_group",
        building=room.building,
        start_time=start,
        end_time=start + timedelta(hours=1),
        capacity=1,
        waitlist_cap=2,
        status=status,
    )


@pytest.mark.django_db
@pytest.mark.parametrize("hours_from_now,status", [(-5, "active"), (30, "cancelled")])
def test_deleting_a_user_does_not_promote_anyone_in_an_ended_or_cancelled_event(
    superuser, room, hours_from_now, status
):
    host, joiner, waiting = person(), person(), person()
    event = small_event(host, room, hours_from_now=hours_from_now if status == "active" else 30)
    EventRegistration.objects.create(user=joiner, event=event, status="registered")
    EventRegistration.objects.create(
        user=waiting, event=event, status="waitlisted", waitlist_position=1
    )
    if status == "cancelled":
        Event.objects.filter(pk=event.pk).update(status="cancelled")
    assert delete_user_in_admin(admin_client(superuser), joiner).status_code == 302
    assert EventRegistration.objects.get(user=waiting, event=event).status == "waitlisted"
    assert not Notification.objects.filter(user=waiting, type="waitlist").exists()


@pytest.mark.django_db
def test_a_host_whose_own_registration_is_gone_still_hands_the_session_over(superuser, room):
    host, member = person(), person()
    booking = rooms.book_room(host, room, tomorrow_at(10), 2)
    register_for_event(user=member, event=booking.event)
    EventRegistration.objects.filter(user=host, event=booking.event).update(status="cancelled")
    assert delete_user_in_admin(admin_client(superuser), host).status_code == 302
    booking.refresh_from_db()
    assert booking.user == member and booking.status == "confirmed"


# --- F5: deleting a room session's Event frees its slot ---------------------------------------


@pytest.fixture
def session(room):
    host = person()
    booking = rooms.book_room(host, room, tomorrow_at(14), 2, title="Doomed session")
    return booking


def slot_is_free(room):
    return not RoomBooking.objects.filter(room=room, status="confirmed").exists()


@pytest.mark.django_db
def test_deleting_a_room_session_in_the_admin_frees_the_slot(superuser, session, room):
    client = admin_client(superuser)
    event_id = session.event_id
    assert client.get(reverse("admin:resources_event_delete", args=[event_id])).status_code == 200
    response = client.post(
        reverse("admin:resources_event_delete", args=[event_id]), {"post": "yes"}
    )
    assert response.status_code == 302
    session.refresh_from_db()
    assert (session.status, session.event_id) == ("cancelled", None)
    assert slot_is_free(room)
    assert rooms.book_room(person(), room, tomorrow_at(14), 2).status == "confirmed"


@pytest.mark.django_db
def test_the_admin_bulk_delete_action_on_events_frees_every_slot(superuser, room):
    first = rooms.book_room(person(), room, tomorrow_at(10), 1)
    second = rooms.book_room(person(), room, tomorrow_at(12), 1)
    response = admin_client(superuser).post(
        reverse("admin:resources_event_changelist"),
        {
            "action": "delete_selected",
            "_selected_action": [first.event_id, second.event_id],
            "post": "yes",
        },
    )
    assert response.status_code == 302
    assert not Event.objects.filter(pk__in=[first.event_id, second.event_id]).exists()
    assert slot_is_free(room)


@pytest.mark.django_db
def test_a_queryset_delete_frees_the_slots_too(room):
    first = rooms.book_room(person(), room, tomorrow_at(10), 1)
    rooms.book_room(person(), room, tomorrow_at(12), 1)
    Event.objects.filter(room_bookings__room=room).delete()
    assert slot_is_free(room)
    assert RoomBooking.objects.filter(pk=first.pk, status="cancelled").exists()


@pytest.mark.django_db
def test_deleting_a_club_that_owns_a_room_session_does_not_leave_the_slot_held(room):
    from resources.models import Club

    host = person()
    booking = rooms.book_room(host, room, tomorrow_at(10), 1)
    club = Club.objects.create(name=f"Gone Club {next(_n)}", description="x", status="approved")
    Event.objects.filter(pk=booking.event_id).update(club=club)
    club.delete()
    assert slot_is_free(room)


@pytest.mark.django_db
def test_deleting_an_ordinary_event_touches_no_booking(room):
    kept = rooms.book_room(person(), room, tomorrow_at(10), 1)
    other = small_event(person(), room, hours_from_now=40)
    other.delete()
    kept.refresh_from_db()
    assert kept.status == "confirmed" and kept.event_id is not None


@pytest.mark.django_db
def test_an_already_cancelled_booking_is_left_as_it_was(room):
    host = person()
    booking = rooms.book_room(host, room, tomorrow_at(10), 1)
    rooms.cancel_booking(booking, host, "", now=timezone.now())
    booking.refresh_from_db()
    event_id = booking.event_id
    Event.objects.filter(pk=event_id).delete()
    booking.refresh_from_db()
    assert booking.status == "cancelled"

"""Phase 16 step 5: the Study rooms tab on the building page, booking and cancelling from it,
My room bookings, and starting a session in a booked room."""

import html as htmllib
import itertools
from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from resources import rooms
from resources.accounts import mark_email_confirmed
from resources.models import (
    Building,
    Event,
    ProfileDetails,
    RoomBlock,
    RoomBooking,
    StudyRoom,
)
from resources.room_rules import DEMO_RESERVATION_LABEL, ROOM_PLACEHOLDER_LABEL

EASTERN = ZoneInfo("America/New_York")
User = get_user_model()
_names = itertools.count(1)


def tomorrow_at(hour, minute=0):
    day = timezone.now().astimezone(EASTERN).date() + timedelta(days=1)
    return datetime.combine(day, time(hour, minute), tzinfo=EASTERN)


def make_building(open_at=time(0), close_at=time(0), **overrides):
    # Equal open and close mean open around the clock, so the tests do not depend on the hour.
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


def make_room(building, **overrides):
    fields = {"building": building, "name": f"Room {next(_names)}", "capacity": 4}
    fields.update(overrides)
    return StudyRoom.objects.create(**fields)


def make_user(confirmed=True):
    user = User.objects.create_user(username=f"s{next(_names)}", password="pw")
    if confirmed:
        mark_email_confirmed(user)
    else:
        ProfileDetails.objects.update_or_create(user=user, defaults={"email_verified": False})
    return user


def tab_url(building, day=None):
    suffix = f"&day={day}" if day else ""
    return f"{reverse('building_detail', args=[building.pk])}?tab=rooms{suffix}"


def post_book(client, room, *starts, day=None):
    data = {"slot": [s.isoformat() for s in starts]}
    if day:
        data["day"] = day
    return client.post(reverse("room_book", args=[room.pk]), data)


def tomorrow_iso():
    return (timezone.now().astimezone(EASTERN).date() + timedelta(days=1)).isoformat()


# --- the tab ---------------------------------------------------------------------


@pytest.mark.django_db
def test_the_tab_only_appears_for_a_building_with_active_rooms(client):
    plain, with_rooms, only_inactive = make_building(), make_building(), make_building()
    make_room(with_rooms)
    make_room(only_inactive, is_active=False)
    assert b"Study rooms" not in client.get(reverse("building_detail", args=[plain.pk])).content
    assert b"?tab=rooms" in client.get(reverse("building_detail", args=[with_rooms.pk])).content
    assert (
        b"?tab=rooms" not in client.get(reverse("building_detail", args=[only_inactive.pk])).content
    )


@pytest.mark.django_db
def test_asking_for_the_tab_of_a_building_without_rooms_says_so(client):
    response = client.get(tab_url(make_building()))
    assert response.status_code == 200
    assert b"No study rooms in this building yet." in response.content


@pytest.mark.django_db
def test_a_signed_out_visitor_sees_slots_read_only_with_a_sign_in_prompt(client):
    building = make_building()
    room = make_room(building, name="Study 4", floor="2", capacity=6, amenities="Whiteboard")
    RoomBooking.objects.create(
        room=room,
        user=make_user(),
        start_time=tomorrow_at(10),
        end_time=tomorrow_at(10, 30),
    )
    response = client.get(tab_url(building, tomorrow_iso()))
    html = response.content.decode()
    assert "Study 4" in html and "Floor 2" in html and "Seats 6" in html and "Whiteboard" in html
    assert 'type="checkbox"' not in html
    assert ">Book<" not in html
    assert "Sign in" in html and "/accounts/login/?next=" in html
    # A chip says what it is in words, not only colour.
    assert "Taken" in html and "Free" in html


@pytest.mark.django_db
def test_a_signed_in_student_sees_pickable_slots_and_a_book_button(client):
    building = make_building()
    make_room(building)
    client.force_login(make_user())
    html = client.get(tab_url(building, tomorrow_iso())).content.decode()
    assert 'type="checkbox" name="slot"' in html
    assert ">Book<" in html
    assert "Sign in</a> to book" not in html


@pytest.mark.django_db
def test_the_day_picker_offers_today_through_fourteen_days_ahead(client):
    building = make_building()
    make_room(building)
    html = client.get(tab_url(building)).content.decode()
    assert html.count('<option value="') == 15
    assert ">Today<" in html and ">Tomorrow<" in html


@pytest.mark.django_db
@pytest.mark.parametrize("junk", ["", "nonsense", "2001-01-01", "2999-01-01"])
def test_a_bad_day_falls_back_to_today(client, junk):
    building = make_building()
    make_room(building)
    response = client.get(tab_url(building, junk))
    assert response.status_code == 200
    assert "Showing today" in response.content.decode()


@pytest.mark.django_db
def test_a_closed_day_says_the_building_is_closed(client):
    building = make_building(None, None)
    from resources.models import BuildingAccessWindow

    BuildingAccessWindow.objects.create(
        building=building,
        schedule_type="term",
        day_type="monday",
        start_time=time(8),
        end_time=time(17),
        access_level="open",
    )
    make_room(building)
    today = timezone.now().astimezone(EASTERN).date()
    closed = next(
        today + timedelta(days=n) for n in range(7) if (today + timedelta(days=n)).weekday() == 5
    )
    html = client.get(tab_url(building, closed.isoformat())).content.decode()
    assert "closed on" in html


@pytest.mark.django_db
def test_placeholder_hours_are_labelled(client):
    building = make_building(None, None)
    make_room(building)
    html = client.get(tab_url(building, tomorrow_iso())).content.decode()
    assert ROOM_PLACEHOLDER_LABEL in html
    other = make_building()
    make_room(other)
    assert ROOM_PLACEHOLDER_LABEL not in client.get(tab_url(other)).content.decode()


@pytest.mark.django_db
def test_demo_rooms_and_bookings_are_labelled_and_noted(client):
    building = make_building()
    room = make_room(building, is_demo=True)
    user = make_user()
    RoomBooking.objects.create(
        room=room,
        user=user,
        start_time=tomorrow_at(10),
        end_time=tomorrow_at(10, 30),
        is_demo=True,
    )
    client.force_login(user)
    html = client.get(tab_url(building, tomorrow_iso())).content.decode()
    assert html.count(DEMO_RESERVATION_LABEL) >= 2  # the room and the booking in My bookings
    assert "Demo rooms are placeholders" in html and "reservation system" in html
    real = make_building()
    make_room(real)
    client.logout()
    assert DEMO_RESERVATION_LABEL not in client.get(tab_url(real)).content.decode()


@pytest.mark.django_db
def test_blocked_and_own_slots_are_marked_in_words(client):
    building = make_building()
    room = make_room(building)
    user = make_user()
    RoomBlock.objects.create(
        room=room, start_time=tomorrow_at(14), end_time=tomorrow_at(15), reason="Repair"
    )
    RoomBooking.objects.create(
        room=room, user=user, start_time=tomorrow_at(10), end_time=tomorrow_at(10, 30)
    )
    client.force_login(user)
    html = client.get(tab_url(building, tomorrow_iso())).content.decode()
    assert "Blocked" in html and "Yours" in html
    assert "Repair" not in html  # the reason is staff's, not shown to students


@pytest.mark.django_db
def test_the_tab_says_when_the_availability_was_read(client):
    building = make_building()
    make_room(building)
    assert "as of" in client.get(tab_url(building)).content.decode()


@pytest.mark.django_db
def test_query_count_does_not_grow_with_ten_rooms(client):
    building = make_building()
    make_room(building)
    user = make_user()
    client.force_login(user)
    url = tab_url(building, tomorrow_iso())
    client.get(url)  # warm caches that are not about rooms
    with CaptureQueriesContext(connection) as one:
        client.get(url)
    for index in range(9):
        room = make_room(building)
        RoomBooking.objects.create(
            room=room,
            user=make_user(),
            start_time=tomorrow_at(9 + index % 3),
            end_time=tomorrow_at(9 + index % 3, 30),
        )
    with CaptureQueriesContext(connection) as ten:
        response = client.get(url)
    assert response.content.decode().count('class="cc-room"') == 10
    assert len(ten) == len(one)


# --- booking ---------------------------------------------------------------------


@pytest.mark.django_db
def test_booking_one_slot_creates_it_and_returns_to_the_tab(client):
    building = make_building()
    room = make_room(building)
    user = make_user()
    client.force_login(user)
    response = post_book(client, room, tomorrow_at(10), day=tomorrow_iso())
    assert response.status_code == 302
    assert response["Location"].startswith(f"/buildings/{building.pk}/?tab=rooms&day=")
    booking = RoomBooking.objects.get()
    assert (booking.user, booking.room, booking.start_time) == (user, room, tomorrow_at(10))
    page = client.get(response["Location"])
    assert "Booked:" in page.content.decode()


@pytest.mark.django_db
def test_booking_two_adjacent_slots_makes_one_hour(client):
    room = make_room(make_building())
    client.force_login(make_user())
    post_book(client, room, tomorrow_at(10, 30), tomorrow_at(10))  # order does not matter
    booking = RoomBooking.objects.get()
    assert booking.end_time - booking.start_time == timedelta(hours=1)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "starts,message",
    [
        ((), "Pick a slot first."),
        (("2027-01-12T10:00:00",), rooms.NOT_A_SLOT),  # no offset
        (("garbage",), rooms.NOT_A_SLOT),
    ],
)
def test_a_bad_form_shows_its_error_on_the_room_and_books_nothing(client, starts, message):
    building = make_building()
    room = make_room(building)
    client.force_login(make_user())
    response = client.post(reverse("room_book", args=[room.pk]), {"slot": list(starts)})
    assert response.status_code == 200
    html = htmllib.unescape(response.content.decode())
    assert message in html and f'id="room-error-{room.pk}"' in html
    assert not RoomBooking.objects.exists()


@pytest.mark.django_db
def test_three_slots_or_two_that_are_apart_are_refused_inline(client):
    room = make_room(make_building())
    client.force_login(make_user())
    three = post_book(client, room, tomorrow_at(10), tomorrow_at(10, 30), tomorrow_at(11))
    apart = post_book(client, room, tomorrow_at(10), tomorrow_at(11))
    assert rooms.BAD_SLOT_COUNT in three.content.decode()
    assert "right next to each other" in apart.content.decode()
    assert not RoomBooking.objects.exists()


@pytest.mark.django_db
def test_a_free_form_time_is_refused_with_the_slot_message(client):
    room = make_room(make_building())
    client.force_login(make_user())
    response = post_book(client, room, tomorrow_at(10, 15))
    assert rooms.NOT_A_SLOT in htmllib.unescape(response.content.decode())
    assert not RoomBooking.objects.exists()


@pytest.mark.django_db
def test_a_taken_slot_keeps_what_was_ticked_and_shows_the_message(client):
    building = make_building()
    room = make_room(building)
    RoomBooking.objects.create(
        room=room, user=make_user(), start_time=tomorrow_at(10), end_time=tomorrow_at(10, 30)
    )
    client.force_login(make_user())
    response = post_book(client, room, tomorrow_at(10), day=tomorrow_iso())
    html = htmllib.unescape(response.content.decode())
    assert response.status_code == 200
    assert rooms.SLOT_TAKEN in html
    assert RoomBooking.objects.count() == 1


@pytest.mark.django_db
def test_the_fourth_booking_shows_the_limit_message(client):
    room = make_room(make_building())
    client.force_login(make_user())
    for hour in (10, 11, 12):
        post_book(client, room, tomorrow_at(hour))
    response = post_book(client, room, tomorrow_at(13))
    assert rooms.TOO_MANY_BOOKINGS in response.content.decode()


@pytest.mark.django_db
def test_booking_needs_a_signed_in_student(client):
    room = make_room(make_building())
    response = post_book(client, room, tomorrow_at(10))
    assert response.status_code == 302 and "/accounts/login/" in response["Location"]
    assert not RoomBooking.objects.exists()


@pytest.mark.django_db
def test_an_unconfirmed_email_cannot_book_just_as_it_cannot_register_for_events(client):
    room = make_room(make_building())
    client.force_login(make_user(confirmed=False))
    response = post_book(client, room, tomorrow_at(10))
    assert response.status_code == 302
    assert response["Location"] == reverse("email_confirm_sent")
    assert not RoomBooking.objects.exists()


@pytest.mark.django_db
def test_booking_is_post_only_and_a_missing_room_is_404(client):
    room = make_room(make_building())
    client.force_login(make_user())
    assert client.get(reverse("room_book", args=[room.pk])).status_code == 405
    assert client.post(reverse("room_book", args=[999999]), {"slot": []}).status_code == 404


# --- cancelling and My bookings --------------------------------------------------


def make_booking(user, room=None, hour=10):
    return RoomBooking.objects.create(
        room=room or make_room(make_building()),
        user=user,
        start_time=tomorrow_at(hour),
        end_time=tomorrow_at(hour, 30),
    )


@pytest.mark.django_db
def test_the_owner_cancels_and_the_slot_is_free_straight_away(client):
    owner = make_user()
    booking = make_booking(owner)
    client.force_login(owner)
    response = client.post(reverse("room_booking_cancel", args=[booking.pk]))
    assert response.status_code == 302
    booking.refresh_from_db()
    assert booking.status == "cancelled"
    other = make_user()
    client.force_login(other)
    post_book(client, booking.room, tomorrow_at(10))
    assert RoomBooking.objects.filter(user=other, status="confirmed").count() == 1


@pytest.mark.django_db
def test_nobody_else_can_cancel_a_booking_through_the_site(client):
    booking = make_booking(make_user())
    client.force_login(make_user())
    response = client.post(reverse("room_booking_cancel", args=[booking.pk]))
    assert response.status_code == 404
    booking.refresh_from_db()
    assert booking.status == "confirmed"


@pytest.mark.django_db
def test_cancel_needs_post_and_login_and_never_redirects_off_site(client):
    owner = make_user()
    booking = make_booking(owner)
    url = reverse("room_booking_cancel", args=[booking.pk])
    assert client.post(url).status_code == 302  # to sign in
    booking.refresh_from_db()
    assert booking.status == "confirmed"
    client.force_login(owner)
    assert client.get(url).status_code == 405
    response = client.post(url, {"next": "https://evil.example/"})
    assert response["Location"] == reverse("my_room_bookings")


@pytest.mark.django_db
def test_my_room_bookings_lists_upcoming_ones_with_cancel_and_start_session(client):
    owner = make_user()
    booking = make_booking(owner)
    RoomBooking.objects.create(
        room=booking.room,
        user=owner,
        start_time=timezone.now() - timedelta(days=2),
        end_time=timezone.now() - timedelta(days=2) + timedelta(minutes=30),
    )
    make_booking(make_user(), hour=15)
    client.force_login(owner)
    html = client.get(reverse("my_room_bookings")).content.decode()
    assert html.count('class="cc-booking-row"') == 1
    assert "Cancel booking" in html and "Start a study session here" in html
    assert f"?booking={booking.pk}" in html


@pytest.mark.django_db
def test_my_room_bookings_has_an_empty_state_and_needs_sign_in(client):
    assert client.get(reverse("my_room_bookings")).status_code == 302
    client.force_login(make_user())
    assert "no upcoming room bookings" in client.get(reverse("my_room_bookings")).content.decode()


@pytest.mark.django_db
def test_labels_say_resources_not_explore(client):
    owner = make_user()
    client.force_login(owner)
    html = client.get(reverse("my_room_bookings")).content.decode()
    assert "Resources" in html and "Explore" not in html


# --- starting a session in the room ----------------------------------------------


def session_post(room_booking, **overrides):
    """A session form for ``room_booking``'s room and times; ``booking=''`` leaves the room out."""
    data = {
        "title": "Calc review",
        "description": "",
        "building": room_booking.room.building_id,
        "location_detail": "",
        "start_time": room_booking.start_time.astimezone(EASTERN).strftime("%Y-%m-%dT%H:%M"),
        "end_time": room_booking.end_time.astimezone(EASTERN).strftime("%Y-%m-%dT%H:%M"),
        "capacity": "",
        "waitlist_cap": 0,
        "meeting_mode": "in_person",
        "visibility": "open",
        "course_tag": "",
        "external_link": "",
        "booking": room_booking.pk,
    }
    data.update(overrides)
    return data


@pytest.mark.django_db
def test_the_session_form_is_prefilled_from_the_booking(client):
    owner = make_user()
    booking = make_booking(owner)
    client.force_login(owner)
    html = client.get(f"{reverse('session_create')}?booking={booking.pk}").content.decode()
    assert booking.room.name in html
    assert f'name="booking" value="{booking.pk}"' in html
    assert booking.start_time.astimezone(EASTERN).strftime("%Y-%m-%dT%H:%M") in html


@pytest.mark.django_db
def test_creating_the_session_puts_it_in_the_room(client):
    owner = make_user()
    booking = make_booking(owner)
    booking.room.floor = "2"
    booking.room.save()
    client.force_login(owner)
    response = client.post(reverse("session_create"), session_post(booking))
    assert response.status_code == 302
    event = Event.objects.get()
    booking.refresh_from_db()
    assert booking.event == event
    assert (event.building, event.location_detail) == (
        booking.room.building,
        f"{booking.room.name}, floor 2",
    )


@pytest.mark.django_db
def test_someone_elses_booking_is_ignored_when_starting_a_session(client):
    owner, other = make_user(), make_user()
    booking = make_booking(owner)
    client.force_login(other)
    page = client.get(f"{reverse('session_create')}?booking={booking.pk}").content.decode()
    assert booking.room.name not in page
    client.post(reverse("session_create"), session_post(booking))
    booking.refresh_from_db()
    assert booking.event is None
    assert Event.objects.filter(created_by=other).count() == 1  # a plain session, no room


@pytest.mark.django_db
def test_a_session_that_does_not_fit_the_booking_is_made_but_says_it_has_no_room(client):
    owner = make_user()
    booking = make_booking(owner)
    client.force_login(owner)
    response = client.post(
        reverse("session_create"),
        session_post(
            booking,
            end_time=(booking.end_time + timedelta(hours=1))
            .astimezone(EASTERN)
            .strftime("%Y-%m-%dT%H:%M"),
        ),
        follow=True,
    )
    assert "not in the room" in response.content.decode()
    booking.refresh_from_db()
    assert booking.event is None and Event.objects.count() == 1


@pytest.mark.django_db
def test_a_plain_session_still_works_without_a_booking(client):
    owner = make_user()
    client.force_login(owner)
    start = tomorrow_at(10)
    response = client.post(
        reverse("session_create"),
        session_post(
            make_booking(make_user()),
            booking="",
            start_time=start.strftime("%Y-%m-%dT%H:%M"),
            end_time=(start + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M"),
        ),
    )
    assert response.status_code == 302
    assert Event.objects.filter(created_by=owner).exists()


# --- step 0: empty states and the admin action --------------------------------------


@pytest.mark.django_db
def test_every_state_of_the_rooms_tab_has_visible_content(client):
    """No account type or room count may produce an empty panel (the reported blank page)."""
    staff = User.objects.create_superuser("root", "r@charlotte.edu", "pw")
    with_rooms, none, inactive = make_building(), make_building(), make_building()
    make_room(with_rooms)
    make_room(inactive, is_active=False)
    for viewer in (None, make_user(), staff):
        client.logout()
        if viewer:
            client.force_login(viewer)
        for building in (with_rooms, none, inactive):
            html = client.get(tab_url(building)).content.decode()
            panel = html.split('id="panel-rooms"')[1].split("</section>")[0]
            visible = " ".join(panel.replace("<", " <").split())
            assert "cc-room" in panel or "No study rooms in this building yet." in panel, (
                viewer,
                building,
            )
            assert len(visible) > 60


@pytest.mark.django_db
def test_the_rooms_tab_works_with_no_javascript_on_the_page(client):
    building = make_building()
    make_room(building)
    html = client.get(tab_url(building)).content.decode()
    panel = html.split('id="panel-rooms"')[1].split("</section>")[0]
    assert "<script" not in panel and "cc-room" in panel


@pytest.mark.django_db
def test_overview_points_to_the_rooms(client):
    building = make_building()
    make_room(building)
    html = client.get(reverse("building_detail", args=[building.pk])).content.decode()
    assert "See open rooms" in html
    plain = make_building()
    assert (
        "See open rooms"
        not in client.get(reverse("building_detail", args=[plain.pk])).content.decode()
    )


@pytest.mark.django_db
def test_admin_action_adds_six_labelled_placeholder_rooms_once(client):
    building = make_building()
    client.force_login(User.objects.create_superuser("root", "r@charlotte.edu", "pw"))
    data = {"action": "add_placeholder_study_rooms", "_selected_action": [building.pk]}
    url = reverse("admin:resources_building_changelist")
    client.post(url, data, follow=True)
    assert StudyRoom.objects.filter(building=building, is_demo=True).count() == 6
    StudyRoom.objects.filter(name="Placeholder Room 1").update(capacity=9)
    response = client.post(url, data, follow=True)
    assert StudyRoom.objects.filter(building=building).count() == 6
    assert StudyRoom.objects.get(name="Placeholder Room 1").capacity == 9  # staff edit kept
    assert "already there" in response.content.decode()


@pytest.mark.django_db
def test_admin_action_needs_permission_to_add_rooms(client):
    from django.contrib.auth.models import Permission

    building = make_building()
    staff = make_user()
    staff.is_staff = True
    staff.save()
    staff.user_permissions.set(
        Permission.objects.filter(codename__in=["change_building", "view_building"])
    )
    client.force_login(staff)
    client.post(
        reverse("admin:resources_building_changelist"),
        {"action": "add_placeholder_study_rooms", "_selected_action": [building.pk]},
        follow=True,
    )
    assert not StudyRoom.objects.exists()

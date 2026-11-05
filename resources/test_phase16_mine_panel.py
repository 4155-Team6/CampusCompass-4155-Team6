"""The "My study rooms" section at the top of the Study rooms tab."""

import itertools
import re
from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from resources import rooms
from resources.accounts import mark_email_confirmed
from resources.events import register_for_event
from resources.models import Building, EventRegistration, RoomBooking, StudyRoom

EASTERN = ZoneInfo("America/New_York")
User = get_user_model()
_n = itertools.count(1)


def at(days, hour):
    day = timezone.now().astimezone(EASTERN).date() + timedelta(days=days)
    return datetime.combine(day, time(hour), tzinfo=EASTERN)


def person():
    u = User.objects.create_user(username=f"q{next(_n)}", password="pw")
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


def room(b):
    return StudyRoom.objects.create(building=b, name=f"Pod {next(_n)}", capacity=6)


def client(u):
    c = Client()
    c.force_login(u)
    return c


def tab(c, b):
    return c.get(f"{reverse('building_detail', args=[b.pk])}?tab=rooms").content.decode()


def book_n(u, b, n):
    """``n`` upcoming study rooms for ``u``: up to three they host (the booking limit), the rest
    sessions of other students that they joined. Spread over days so no run or overlap rule bites.
    """
    r, made = room(b), []
    for i in range(n):
        if i < 3:
            made.append(rooms.book_room(u, r, at(1 + i, 8), 1, title=f"Mine {i}"))
        else:
            booking = rooms.book_room(person(), r, at(1 + i, 10), 1, title=f"Mine {i}")
            register_for_event(user=u, event=booking.event)
            made.append(booking)
    return made


def rows(html):
    return len(re.findall(r'class="cc-booking-row"', html))


@pytest.mark.django_db
def test_it_sits_above_the_day_picker_and_below_nothing_else(building):
    room(building)
    u = person()
    html = tab(client(u), building)
    assert html.index("My study rooms") < html.index('id="room-day"')
    assert html.count("My study rooms") == 1  # no second copy at the bottom


@pytest.mark.django_db
def test_zero_bookings_is_one_compact_line(building):
    room(building)
    html = tab(client(person()), building)
    assert html.count("Nothing booked yet.") == 1
    section = html.split('aria-labelledby="my-bookings"')[1].split("</section>")[0]
    assert (
        "cc-booking-row" not in section and "Show all" not in section and "cc-empty" not in section
    )


@pytest.mark.django_db
def test_one_booking_shows_no_toggle(building):
    room(building)
    u = person()
    book_n(u, building, 1)
    section = (
        tab(client(u), building).split('aria-labelledby="my-bookings"')[1].split("</section>")[0]
    )
    assert rows(section) == 1 and "Show all" not in section and "(1)" in section


@pytest.mark.django_db
def test_five_bookings_show_the_next_three_and_the_rest_behind_show_all(building):
    room(building)
    u = person()
    made = book_n(u, building, 5)
    section = (
        tab(client(u), building).split('aria-labelledby="my-bookings"')[1].split("</section>")[0]
    )
    assert "Show all 5" in section and "(5)" in section
    shown, hidden = (
        section.split('<details class="cc-show-all"')[0],
        section.split('<details class="cc-show-all"')[1],
    )
    assert rows(shown) == 3 and rows(hidden) == 2
    soonest = [b.event.title for b in sorted(made, key=lambda b: b.start_time)]
    for title in soonest[:3]:
        assert title in shown
    for title in soonest[3:]:
        assert title in hidden and title not in shown


@pytest.mark.django_db
def test_signed_out_visitors_do_not_get_the_section(building):
    room(building)
    assert "My study rooms" not in tab(Client(), building)


def count_rows(c, b):
    return rows(tab(c, b).split('aria-labelledby="my-bookings"')[1].split("</section>")[0])


@pytest.mark.django_db
def test_the_list_updates_in_place_after_book_move_cancel_and_leave(building):
    r, host, other = room(building), person(), person()
    c = client(host)
    # book
    c.post(
        reverse("room_book", args=[r.pk]),
        {"slot": [at(2, 10).isoformat()], "day": at(2, 10).date().isoformat()},
    )
    assert count_rows(c, building) == 1
    booking = RoomBooking.objects.get(user=host)
    # move
    c.post(
        reverse("room_booking_move", args=[booking.pk]),
        {"room": r.pk, "slot": at(2, 14).isoformat(), "day": at(2, 14).date().isoformat()},
    )
    page = tab(c, building)
    assert (
        count_rows(c, building) == 1
        and "2:00 PM" in page.split('aria-labelledby="my-bookings"')[1].split("</section>")[0]
    )
    # join someone else's session, then leave it from the list and land back on the tab
    theirs = rooms.book_room(other, r, at(3, 10), 1)
    register_for_event(user=host, event=theirs.event)
    assert count_rows(c, building) == 2
    response = c.post(
        reverse("event_unregister", args=[theirs.event.pk]),
        {"next": f"{reverse('building_detail', args=[building.pk])}?tab=rooms#tabs"},
    )
    assert response["Location"].startswith(f"/buildings/{building.pk}/?tab=rooms")
    assert EventRegistration.objects.get(user=host, event=theirs.event).status == "cancelled"
    assert count_rows(c, building) == 1
    # cancel
    c.post(
        reverse("room_booking_cancel", args=[booking.pk]),
        {"next": f"/buildings/{building.pk}/?tab=rooms"},
    )
    assert count_rows(c, building) == 0
    assert "Nothing booked yet." in tab(c, building)


@pytest.mark.django_db
def test_leave_never_redirects_off_site(building):
    r, host, other = room(building), person(), person()
    theirs = rooms.book_room(other, r, at(2, 10), 1)
    register_for_event(user=host, event=theirs.event)
    response = client(host).post(
        reverse("event_unregister", args=[theirs.event.pk]), {"next": "https://evil.example/"}
    )
    assert response["Location"] == reverse("event_detail", args=[theirs.event.pk])


@pytest.mark.django_db
def test_leave_and_cancel_in_the_list_carry_the_tab_as_next(building):
    host, other = person(), person()
    book_n(host, building, 1)
    theirs = rooms.book_room(other, room(building), at(3, 10), 1)
    register_for_event(user=host, event=theirs.event)
    section = (
        tab(client(host), building).split('aria-labelledby="my-bookings"')[1].split("</section>")[0]
    )
    assert len(re.findall(r'name="next" value="/buildings/\d+/\?tab=rooms', section)) >= 2

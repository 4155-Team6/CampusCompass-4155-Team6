"""Phase 16 v2, step 5: where students see their room sessions."""

import itertools
from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from resources import rooms
from resources.accounts import mark_email_confirmed
from resources.calendar_feed import token_for
from resources.events import cancel_event, register_for_event
from resources.models import Building, EventRegistration, StudyRoom

EASTERN = ZoneInfo("America/New_York")
User = get_user_model()
_n = itertools.count(1)


def tomorrow_at(hour, minute=0):
    day = timezone.now().astimezone(EASTERN).date() + timedelta(days=1)
    return datetime.combine(day, time(hour, minute), tzinfo=EASTERN)


def person():
    u = User.objects.create_user(username=f"s{next(_n)}", password="pw")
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


def room(building, **kw):
    return StudyRoom.objects.create(
        building=building, name=f"Pod {next(_n)}", capacity=6, floor=kw.pop("floor", "2"), **kw
    )


def login(u, csrf=False):
    c = Client(enforce_csrf_checks=csrf)
    c.force_login(u)
    return c


@pytest.mark.django_db
def test_my_study_rooms_lists_hosted_and_joined_soonest_first(building):
    a, b, host, guest = room(building), room(building), person(), person()
    first = rooms.book_room(guest, a, tomorrow_at(9), 2, title="Guest hosts")
    mine = rooms.book_room(host, b, tomorrow_at(15), 2, title="I host")
    register_for_event(user=host, event=first.event)
    rows = rooms.my_study_rooms(host)
    assert [(r.booking.pk, r.hosting) for r in rows] == [(first.pk, False), (mine.pk, True)]
    assert rows[0].others == 1  # the other member is the guest, host is not counted as "others"


@pytest.mark.django_db
def test_the_list_shows_role_leave_cancel_and_move_and_works_on_the_profile_too(building):
    a, host, guest = room(building), person(), person()
    booking = rooms.book_room(host, a, tomorrow_at(9), 2, title="Mine")
    theirs = rooms.book_room(guest, a, tomorrow_at(13), 2, title="Theirs")
    register_for_event(user=host, event=theirs.event)
    for url in (reverse("my_room_bookings"), reverse("profile")):
        html = login(host).get(url).content.decode()
        assert "You host this" in html and "Joined" in html and "Mine" in html and "Theirs" in html
        assert "Cancel booking" in html and "Move" in html
        assert f"move={booking.pk}" in html
        assert reverse("event_unregister", args=[theirs.event.pk]) in html


@pytest.mark.django_db
def test_leave_from_the_list_removes_the_joined_session_and_a_host_with_nobody_has_no_leave(
    building,
):
    a, host, guest = room(building), person(), person()
    session = rooms.book_room(guest, a, tomorrow_at(13), 2).event
    register_for_event(user=host, event=session)
    alone = rooms.book_room(host, a, tomorrow_at(9), 2)
    client = login(host, csrf=True)
    html = client.get(reverse("my_room_bookings")).content.decode()
    assert html.count(f'action="{reverse("event_unregister", args=[alone.event.pk])}"') == 0
    import re

    token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', html).group(1)
    response = client.post(
        reverse("event_unregister", args=[session.pk]), {"csrfmiddlewaretoken": token}
    )
    assert response.status_code == 302
    assert EventRegistration.objects.get(event=session, user=host).status == "cancelled"
    assert all(r.hosting for r in rooms.my_study_rooms(host))


@pytest.mark.django_db
def test_a_host_with_others_in_the_session_gets_leave_and_the_cancel_text_counts_them(building):
    a, host, guest = room(building), person(), person()
    booking = rooms.book_room(host, a, tomorrow_at(9), 2)
    register_for_event(user=guest, event=booking.event)
    html = login(host).get(reverse("my_room_bookings")).content.decode()
    assert reverse("event_unregister", args=[booking.event.pk]) in html
    assert "1 other who joined is told" in html


@pytest.mark.django_db
def test_cancelled_and_ended_rooms_drop_off_the_list(building):
    a, host = room(building), person()
    booking = rooms.book_room(host, a, tomorrow_at(9), 2)
    assert len(rooms.my_study_rooms(host)) == 1
    cancel_event(actor=host, event=booking.event)
    assert rooms.my_study_rooms(host) == []


@pytest.mark.django_db
def test_my_study_rooms_query_count_is_flat(building):
    a, host = room(building), person()
    guest = person()
    rooms.book_room(host, a, tomorrow_at(9), 2)
    with CaptureQueriesContext(connection) as one:
        rooms.my_study_rooms(host)
    for hour in (11, 13, 15):
        r = room(building)
        b = (
            rooms.book_room(guest, r, tomorrow_at(hour), 2)
            if hour != 15
            else rooms.book_room(person(), r, tomorrow_at(hour), 2)
        )
        register_for_event(user=host, event=b.event)
    with CaptureQueriesContext(connection) as many:
        rooms.my_study_rooms(host)
    assert len(many) == len(one)


# --- the rest of the app --------------------------------------------------------------


@pytest.mark.django_db
def test_a_room_session_shows_in_my_events_for_the_host_and_for_someone_who_joined(building):
    a, host, guest = room(building), person(), person()
    booking = rooms.book_room(host, a, tomorrow_at(9), 2, title="Library crew")
    register_for_event(user=guest, event=booking.event)
    for viewer in (host, guest):
        html = login(viewer).get(reverse("my_events")).content.decode()
        assert "Library crew" in html


@pytest.mark.django_db
def test_an_open_room_session_is_listed_on_the_study_page(building):
    a, host = room(building), person()
    rooms.book_room(host, a, tomorrow_at(9), 2, title="Open study hour")
    html = login(person()).get(reverse("study")).content.decode()
    assert "Open study hour" in html


@pytest.mark.django_db
def test_a_friends_only_room_session_is_not_listed_on_the_study_page_for_strangers(building):
    a, host = room(building), person()
    rooms.book_room(host, a, tomorrow_at(9), 2, title="Quiet friends", visibility="friends_only")
    assert "Quiet friends" not in login(person()).get(reverse("study")).content.decode()


def feed(user):
    return Client().get(reverse("calendar_feed", args=[token_for(user)])).content.decode()


def unfold(text):
    return text.replace("\r\n ", "")


@pytest.mark.django_db
def test_the_calendar_feed_has_the_room_session_with_the_room_as_location(building):
    a, host, guest = room(building, floor="3"), person(), person()
    booking = rooms.book_room(host, a, tomorrow_at(9), 2, title="Feed me")
    register_for_event(user=guest, event=booking.event)
    for viewer in (host, guest):
        text = unfold(feed(viewer))
        assert "SUMMARY:Feed me" in text
        assert f"LOCATION:{building.name}\\, {a.name}\\, floor 3" in text
        assert "STATUS:CANCELLED" not in text


@pytest.mark.django_db
def test_a_move_changes_the_feed_entry_and_a_cancel_marks_it_cancelled(building):
    a, host = room(building), person()
    booking = rooms.book_room(host, a, tomorrow_at(9), 2, title="Moving target")
    before = unfold(feed(host))
    rooms.move_booking(host, booking, a, tomorrow_at(14))
    after = unfold(feed(host))
    assert before != after and "T140000" in after and "T090000" not in after
    cancel_event(actor=host, event=booking.event)
    assert "STATUS:CANCELLED" in unfold(feed(host))


@pytest.mark.django_db
def test_the_event_page_offers_a_one_off_add_to_calendar_with_the_room(building):
    a, host = room(building, floor="1"), person()
    booking = rooms.book_room(host, a, tomorrow_at(9), 2, title="Add me")
    client = login(host)
    page = client.get(reverse("event_detail", args=[booking.event.pk])).content.decode()
    assert "Add to calendar" in page
    ics = unfold(client.get(reverse("event_ics", args=[booking.event.pk])).content.decode())
    assert f"{a.name}\\, floor 1" in ics and "SUMMARY:Add me" in ics

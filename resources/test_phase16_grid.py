"""Phase 16 v2, step 2: the slot grid for other students, Join, and what a private slot leaks."""

import html as htmllib
import itertools
import re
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
from resources.friends import accept_friendship, request_friendship
from resources.models import Building, EventRegistration, StudyRoom

EASTERN = ZoneInfo("America/New_York")
User = get_user_model()
_n = itertools.count(1)


def tomorrow_at(hour, minute=0):
    day = timezone.now().astimezone(EASTERN).date() + timedelta(days=1)
    return datetime.combine(day, time(hour, minute), tzinfo=EASTERN)


def tomorrow_iso():
    return (timezone.now().astimezone(EASTERN).date() + timedelta(days=1)).isoformat()


def person(username=None, **kw):
    u = User.objects.create_user(username=username or f"person{next(_n)}", password="pw", **kw)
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


def make_room(building, **kw):
    return StudyRoom.objects.create(
        building=building, name=f"Room {next(_n)}", capacity=kw.pop("capacity", 4), **kw
    )


def page(viewer, building):
    c = Client(enforce_csrf_checks=True)
    if viewer:
        c.force_login(viewer)
    response = c.get(
        f"{reverse('building_detail', args=[building.pk])}?tab=rooms&day={tomorrow_iso()}"
    )
    full = htmllib.unescape(response.content.decode())
    # Only the rooms panel: the page's side column lists open sessions to anyone, as it always did.
    return c, full.split('id="panel-rooms"')[1].split("<aside")[0]


def befriend(a, b):
    request_friendship(requester=a, addressee=b)
    accept_friendship(actor=b, other=a)


@pytest.mark.django_db
def test_an_open_session_shows_title_head_count_and_a_join_button_that_works(building):
    r, host, other = make_room(building, capacity=4), person(username="hosty"), person()
    rooms.book_room(host, r, tomorrow_at(10), 2, title="Calc review")
    client, html = page(other, building)
    assert "Calc review" in html and "1 of 4 going" in html
    form = re.search(
        r'<form method="post" action="(/events/\d+/register/)">.*?name="csrfmiddlewaretoken" value="([^"]+)"',
        html,
        re.S,
    )
    assert form, "no Join form"
    response = client.post(form.group(1), {"csrfmiddlewaretoken": form.group(2)})
    assert response.status_code == 302
    assert EventRegistration.objects.filter(user=other, status="registered").count() == 1
    _, after = page(other, building)
    assert "2 of 4 going" in after and "Joined" in after
    assert not re.search(r'action="/events/\d+/register/"', after)


@pytest.mark.django_db
def test_the_host_sees_their_slot_as_theirs_and_no_join_button(building):
    r, host = make_room(building), person()
    rooms.book_room(host, r, tomorrow_at(10), 1)
    _, html = page(host, building)
    assert "Yours" in html and "You host this" in html
    assert not re.search(r'action="/events/\d+/register/"', html)


@pytest.mark.django_db
def test_a_full_session_shows_full_and_no_join(building):
    r, host = make_room(building, capacity=1), person()
    rooms.book_room(host, r, tomorrow_at(10), 1, title="Tiny")
    _, html = page(person(), building)
    assert "Tiny" in html and ">Full<" in html
    assert not re.search(r'action="/events/\d+/register/"', html)


@pytest.mark.django_db
def test_a_friends_only_slot_is_just_taken_for_a_stranger_and_leaks_nothing(building):
    r = make_room(building)
    host = person(username="secrethost", first_name="Secret", last_name="Person")
    rooms.book_room(host, r, tomorrow_at(10), 2, title="Private plans", visibility="friends_only")
    for viewer in (person(), None):
        _, html = page(viewer, building)
        assert "Taken" in html
        for leak in ("Private plans", "secrethost", "Secret Person", "going"):
            assert leak not in html, (viewer, leak)
        assert not re.search(r'action="/events/\d+/register/"', html)


@pytest.mark.django_db
def test_a_friends_only_slot_shows_its_title_to_a_friend_of_the_host(building):
    r, host, friend = make_room(building), person(), person()
    befriend(host, friend)
    rooms.book_room(host, r, tomorrow_at(10), 2, title="Friends plans", visibility="friends_only")
    _, html = page(friend, building)
    assert "Friends plans" in html and "1 of 4 going" in html


@pytest.mark.django_db
def test_a_signed_out_visitor_sees_taken_and_no_title_even_for_an_open_session(building):
    r, host = make_room(building), person()
    rooms.book_room(host, r, tomorrow_at(10), 2, title="Open plans")
    _, html = page(None, building)
    assert "Taken" in html and "Open plans" not in html


@pytest.mark.django_db
def test_the_loser_of_the_race_gets_the_message_and_a_link_to_join_if_the_session_is_open(building):
    r, winner, loser = make_room(building), person(), person()
    rooms.book_room(winner, r, tomorrow_at(10), 2, title="Winners")
    client = Client()
    client.force_login(loser)
    response = client.post(
        reverse("room_book", args=[r.pk]),
        {"slot": [tomorrow_at(10).isoformat()], "day": tomorrow_iso()},
    )
    html = htmllib.unescape(response.content.decode())
    assert rooms.SLOT_TAKEN in html and "Join that session instead" in html


@pytest.mark.django_db
def test_no_join_link_when_the_winning_session_is_private_to_the_loser(building):
    r, winner, loser = make_room(building), person(), person()
    rooms.book_room(winner, r, tomorrow_at(10), 2, title="Secret", visibility="friends_only")
    client = Client()
    client.force_login(loser)
    response = client.post(
        reverse("room_book", args=[r.pk]), {"slot": [tomorrow_at(10).isoformat()]}
    )
    html = htmllib.unescape(response.content.decode())
    assert rooms.SLOT_TAKEN in html
    assert "Join that session instead" not in html and "Secret" not in html


@pytest.mark.django_db
def test_booking_through_the_page_makes_a_session_with_the_chosen_title_and_visibility(building):
    r, host = make_room(building), person()
    client = Client()
    client.force_login(host)
    client.post(
        reverse("room_book", args=[r.pk]),
        {"slot": [tomorrow_at(10).isoformat()], "title": "My title", "friends_only": "on"},
    )
    event = rooms.upcoming_bookings(host).get().event
    assert (event.title, event.visibility, event.created_by) == ("My title", "friends_only", host)


@pytest.mark.django_db
def test_an_overlong_title_is_refused_inline(building):
    r, host = make_room(building), person()
    client = Client()
    client.force_login(host)
    response = client.post(
        reverse("room_book", args=[r.pk]),
        {"slot": [tomorrow_at(10).isoformat()], "title": "t" * 81},
    )
    assert rooms.TITLE_TOO_LONG in htmllib.unescape(response.content.decode())
    assert not rooms.upcoming_bookings(host).exists()


@pytest.mark.django_db
def test_query_count_is_flat_with_ten_rooms_and_five_sessions(building):
    viewer = person()
    first = make_room(building)
    rooms.book_room(person(), first, tomorrow_at(9), 1)
    client = Client()
    client.force_login(viewer)
    url = f"{reverse('building_detail', args=[building.pk])}?tab=rooms&day={tomorrow_iso()}"
    client.get(url)
    with CaptureQueriesContext(connection) as small:
        client.get(url)
    friend = person()
    befriend(viewer, friend)
    for index in range(9):
        room = make_room(building)
        if index < 4:
            rooms.book_room(
                friend if index % 2 else person(),
                room,
                tomorrow_at(11 + index),
                2,
                visibility="friends_only" if index % 2 else "open",
            )
    with CaptureQueriesContext(connection) as big:
        response = client.get(url)
    assert response.content.decode().count('class="cc-room"') == 10
    assert len(big) == len(small)

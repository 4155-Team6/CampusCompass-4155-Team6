"""A NUL byte anywhere in a POST body is refused with a 400, never a 500 (final edge-case audit, F1).

PostgreSQL cannot store a NUL, and several views read ``request.POST`` by hand (room title, friend
username, new email address, report note, ids), so the form fields' own NUL check never ran. The URL
and query string were already guarded; this covers the body, for both form encodings.
"""

import itertools
from datetime import datetime, time, timedelta
from decimal import Decimal
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.utils import timezone

from resources import announcements, clubs, rooms
from resources.accounts import mark_email_confirmed
from resources.models import (
    Building,
    Club,
    ClubMembership,
    EmailLog,
    Event,
    Report,
    RoomBooking,
    StudyRoom,
)
from resources.request_guards import REFUSED

User = get_user_model()
EASTERN = ZoneInfo("America/New_York")
_n = itertools.count(1)
NUL = "a\x00b"
URLENCODED = "application/x-www-form-urlencoded"


def person(**kw):
    u = User.objects.create_user(username=f"nul{next(_n)}", password="pw", **kw)
    mark_email_confirmed(u)
    return u


def client_for(user=None):
    c = Client(raise_request_exception=False)
    if user:
        c.force_login(user)
    return c


def tomorrow_at(hour):
    day = timezone.now().astimezone(EASTERN).date() + timedelta(days=1)
    return datetime.combine(day, time(hour), tzinfo=EASTERN)


@pytest.fixture
def world(db):
    building = Building.objects.create(
        name=f"Nul Hall {next(_n)}",
        campus_number="1",
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
        building_type="academic",
        typical_open_time=time(0),
        typical_close_time=time(0),
    )
    room = StudyRoom.objects.create(building=building, name="Pod", capacity=4)
    host = person()
    booking = rooms.book_room(host, room, tomorrow_at(9), 1)
    club = Club.objects.create(name=f"Nul Club {next(_n)}", description="x", status="approved")
    clubs.seed_default_roles(club)
    roles = {r.rank: r for r in club.roles.all()}
    president, member = person(), person()
    ClubMembership.objects.create(user=president, club=club, role=roles[1], status="active")
    ClubMembership.objects.create(user=member, club=club, role=roles[5], status="active")
    announcement = announcements.post_announcement(actor=president, club=club, title="News")
    return {
        "room": room,
        "host": host,
        "booking": booking,
        "member": member,
        "announcement": announcement,
        "club": club,
        "session": booking.event,
    }


def cases(world):
    """(label, signed-in user, url, data): each a view that reads the POST by hand."""
    room, host, booking = world["room"], world["host"], world["booking"]
    return [
        (
            "room title",
            host,
            f"/rooms/{room.pk}/book/",
            {"slot": [tomorrow_at(13).isoformat()], "title": NUL},
        ),
        ("friend username", host, "/friends/request/", {"username": NUL}),
        ("new email address", host, "/accounts/email/", {"email": "a\x00@charlotte.edu"}),
        (
            "announcement report note",
            world["member"],
            f"/clubs/{world['club'].pk}/announcements/{world['announcement'].pk}/report/",
            {"reason": "spam", "note": NUL},
        ),
        ("invite user_id", host, f"/events/{world['session'].pk}/invite/", {"user_id": "1\x00"}),
        (
            "move room id",
            host,
            f"/rooms/bookings/{booking.pk}/move/",
            {"room": "1\x00", "slot": [tomorrow_at(15).isoformat()]},
        ),
    ]


LABELS = [
    "room title",
    "friend username",
    "new email address",
    "announcement report note",
    "invite user_id",
    "move room id",
]


@pytest.mark.django_db
@pytest.mark.parametrize("label", LABELS)
@pytest.mark.parametrize("encoding", ["multipart", "urlencoded"])
def test_a_nul_in_the_body_is_a_400_for_each_view_that_reads_the_post_by_hand(
    world, label, encoding
):
    _, user, url, data = next(c for c in cases(world) if c[0] == label)
    client = client_for(user)
    if encoding == "multipart":
        response = client.post(url, data)  # the test client's default is multipart/form-data
    else:
        response = client.post(url, urlencode(data, doseq=True), content_type=URLENCODED)
    assert response.status_code == 400, (label, encoding, response.status_code)
    assert REFUSED in response.content.decode()


@pytest.mark.django_db
def test_nothing_is_saved_when_the_body_is_refused(world):
    client = client_for(world["host"])
    before = (
        RoomBooking.objects.count(),
        Event.objects.count(),
        Report.objects.count(),
        EmailLog.objects.count(),
    )
    client.post(
        f"/rooms/{world['room'].pk}/book/", {"slot": [tomorrow_at(13).isoformat()], "title": NUL}
    )
    client_for(world["member"]).post(
        f"/clubs/{world['club'].pk}/announcements/{world['announcement'].pk}/report/",
        {"reason": "spam", "note": NUL},
    )
    assert before == (
        RoomBooking.objects.count(),
        Event.objects.count(),
        Report.objects.count(),
        EmailLog.objects.count(),
    )


@pytest.mark.django_db
def test_a_nul_in_a_field_name_is_refused_too(world):
    response = client_for(world["host"]).post("/friends/request/", {"user\x00name": "x"})
    assert response.status_code == 400


@pytest.mark.django_db
def test_a_nul_in_an_ordinary_form_field_is_also_a_400_not_a_validation_page(world):
    response = client_for(world["host"]).post(
        "/reports/new/", {"target": "building:1", "description": "a\x00 long enough"}
    )
    assert response.status_code == 400


@pytest.mark.django_db
def test_normal_posts_still_work_in_both_encodings(world):
    room, host = world["room"], world["host"]
    multipart = client_for(host).post(
        f"/rooms/{room.pk}/book/", {"slot": [tomorrow_at(13).isoformat()], "title": "Calc review"}
    )
    assert multipart.status_code == 302
    form = urlencode(
        {"slot": [tomorrow_at(17).isoformat()], "title": "Ünïcode ✓ title"}, doseq=True
    )
    urlenc = client_for(host).post(f"/rooms/{room.pk}/book/", form, content_type=URLENCODED)
    assert urlenc.status_code in (200, 302)  # a booking-limit message is a 200, not a refusal
    assert RoomBooking.objects.filter(room=room).count() >= 2
    assert Event.objects.filter(title="Calc review").exists()


@pytest.mark.django_db
def test_a_json_or_empty_body_is_left_alone(world):
    client = client_for(world["host"])
    assert client.post("/friends/request/", "", content_type=URLENCODED).status_code != 400
    assert (
        client.post("/friends/request/", "{}", content_type="application/json").status_code != 500
    )


@pytest.mark.django_db
def test_get_requests_and_the_old_url_guard_are_unchanged(world):
    client = client_for(world["host"])
    assert client.get("/map/").status_code == 200
    assert client.get("/clubs/?q=a%00b").status_code == 400

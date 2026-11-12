"""Ids that are not whole numbers, from a form or a query string, never cause a 500 (audit F2, F3).

``int()`` rejects what ``str.isdigit()`` accepts (``"²"``, Arabic-Indic digits), and a value with 20
digits overflows the integer column on PostgreSQL, so every place that turned request text into an id
could crash. They now go through ``request_ids.positive_int`` and an unusable id simply matches nothing.
"""

import itertools
from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.utils import timezone

from resources import announcements, clubs, rooms
from resources.accounts import mark_email_confirmed
from resources.models import Building, Club, ClubMembership, StudyRoom

User = get_user_model()
EASTERN = ZoneInfo("America/New_York")
_n = itertools.count(1)
# Not a whole number, or not a usable one: letters, other-script digits, signs, floats, an exponent,
# a number far too big for the column, and the empty value.
BAD_IDS = ["abc", "²", "٣", "-1", "1.5", "1e3", "9" * 25, "", "0"]


def person():
    u = User.objects.create_user(username=f"id{next(_n)}", password="pw")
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
        name=f"Id Hall {next(_n)}",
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
    club = Club.objects.create(name=f"Id Club {next(_n)}", description="x", status="approved")
    clubs.seed_default_roles(club)
    roles = {r.rank: r for r in club.roles.all()}
    president, member = person(), person()
    ClubMembership.objects.create(user=president, club=club, role=roles[1], status="active")
    ClubMembership.objects.create(user=member, club=club, role=roles[5], status="active")
    announcement = announcements.post_announcement(actor=president, club=club, title="News")
    return locals()


# --- ids in a POST (F2) ------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize("bad", BAD_IDS)
def test_moving_a_booking_to_a_room_id_that_is_not_a_room_is_a_404_not_a_500(world, bad):
    response = client_for(world["host"]).post(
        f"/rooms/bookings/{world['booking'].pk}/move/",
        {"room": bad, "slot": [tomorrow_at(15).isoformat()]},
    )
    assert response.status_code == 404, (bad, response.status_code)


@pytest.mark.django_db
@pytest.mark.parametrize("bad", BAD_IDS)
def test_inviting_a_user_id_that_is_not_a_user_is_a_404_not_a_500(world, bad):
    response = client_for(world["host"]).post(
        f"/events/{world['booking'].event_id}/invite/", {"user_id": bad}
    )
    assert response.status_code == 404, (bad, response.status_code)


@pytest.mark.django_db
@pytest.mark.parametrize("bad", BAD_IDS)
def test_transferring_a_club_to_an_id_that_is_not_a_user_is_a_404_not_a_500(world, bad):
    response = client_for(world["president"]).post(
        f"/clubs/{world['club'].pk}/transfer/submit/", {"new_president": bad}
    )
    assert response.status_code == 404, (bad, response.status_code)


@pytest.mark.django_db
@pytest.mark.parametrize("bad", BAD_IDS)
def test_passing_a_nomination_to_an_id_that_is_not_a_user_is_a_404_not_a_500(world, bad):
    response = client_for(world["member"]).post(
        f"/clubs/{world['club'].pk}/nomination/pass/", {"to_user": bad}
    )
    assert response.status_code == 404, (bad, response.status_code)


@pytest.mark.django_db
@pytest.mark.parametrize("bad", BAD_IDS)
def test_picking_a_club_id_that_is_not_one_of_yours_is_not_a_500(world, bad):
    response = client_for(world["president"]).post("/events/new/", {"club": bad})
    assert response.status_code in (200, 302, 403, 404), (bad, response.status_code)


@pytest.mark.django_db
@pytest.mark.parametrize("bad", ["abc", "²", "٣", "9" * 25, "-1"])
def test_pinning_with_an_unpin_id_that_is_not_an_announcement_is_not_a_500(world, bad):
    response = client_for(world["president"]).post(
        f"/clubs/{world['club'].pk}/announcements/{world['announcement'].pk}/pin/", {"unpin": bad}
    )
    assert response.status_code in (200, 302, 404), (bad, response.status_code)


@pytest.mark.django_db
def test_the_real_ids_still_work(world):
    ok = client_for(world["host"]).post(
        f"/rooms/bookings/{world['booking'].pk}/move/",
        {"room": world["room"].pk, "slot": [tomorrow_at(15).isoformat()]},
    )
    assert ok.status_code == 302
    friend = person()
    invited = client_for(world["host"]).post(
        f"/events/{world['booking'].event_id}/invite/", {"user_id": friend.pk}
    )
    assert invited.status_code == 302


@pytest.mark.django_db
def test_the_id_helper_accepts_only_plain_positive_numbers_of_a_sane_size():
    from resources.request_ids import positive_int

    assert [positive_int(v) for v in ("1", "42", "000007", "999999999")] == [1, 42, 7, 999999999]
    for bad in (
        None,
        "",
        " ",
        "0",
        "-1",
        "1.5",
        "1e3",
        "abc",
        "²",
        "٣",
        "９",
        "1" * 10,
        "9" * 25,
        5,
        ["1"],
    ):
        assert positive_int(bad) is None, bad


@pytest.mark.django_db
@pytest.mark.parametrize("bad", ["abc", "²", "٣", "9" * 25, "-1", "1.5", ""])
def test_favouriting_an_id_that_is_not_a_place_is_a_404(world, bad):
    response = client_for(world["member"]).post(
        "/favorites/toggle/", {"target_type": "building", "target_id": bad}
    )
    assert response.status_code == 404, (bad, response.status_code)


# --- ids in a query string (F3) -----------------------------------------------------------

JUNK_QUERY = ["²", "٣", "９", "-1", "1.5", "9" * 20, "9" * 5000]
FILTERS = [
    ("/events/", "club", "student"),
    ("/events/new/", "club", "president"),
    ("/study/", "building", "student"),
    ("/study/new/", "booking", "student"),
    ("/notifications/", "before", "student"),
    ("/clubs/{club}/announcements/", "page", "president"),
    ("/clubs/{club}/announcements/", "edit", "president"),
    ("/clubs/{club}/announcements/", "delete", "president"),
    ("/clubs/{club}/announcements/", "pin", "president"),
]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "junk", JUNK_QUERY, ids=lambda v: v[:6] + (f"...({len(v)})" if len(v) > 6 else "")
)
@pytest.mark.parametrize("path,param,actor", FILTERS)
def test_an_id_filter_that_is_not_a_usable_id_is_ignored_not_a_500(world, path, param, actor, junk):
    user = world["president"] if actor == "president" else world["member"]
    response = client_for(user).get(path.format(club=world["club"].pk), {param: junk})
    assert response.status_code in (200, 302), (path, param, junk[:10], response.status_code)


@pytest.mark.django_db
def test_a_real_id_in_a_filter_still_filters(world):
    response = client_for(world["member"]).get("/events/", {"club": world["club"].pk})
    assert response.status_code == 200
    page = client_for(world["president"]).get(
        f"/clubs/{world['club'].pk}/announcements/", {"edit": world["announcement"].pk}
    )
    assert page.status_code == 200 and "News" in page.content.decode()
    study = client_for(world["member"]).get("/study/", {"building": world["building"].pk})
    assert study.status_code == 200


@pytest.mark.django_db
def test_the_page_number_falls_back_to_the_first_page(world):
    for junk in ("²", "9" * 5000, "0", "-3", "abc"):
        response = client_for(world["president"]).get(
            f"/clubs/{world['club'].pk}/announcements/", {"page": junk}
        )
        assert response.status_code == 200

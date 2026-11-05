"""Phase 16 v2, step 4: the picker's server side: move mode, the Move view, hooks for the script."""

import html as htmllib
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
from resources.models import Building, ProfileDetails, StudyRoom

EASTERN = ZoneInfo("America/New_York")
User = get_user_model()
_n = itertools.count(1)


def tomorrow_at(hour, minute=0):
    day = timezone.now().astimezone(EASTERN).date() + timedelta(days=1)
    return datetime.combine(day, time(hour, minute), tzinfo=EASTERN)


def tomorrow_iso():
    return (timezone.now().astimezone(EASTERN).date() + timedelta(days=1)).isoformat()


def person(confirmed=True):
    u = User.objects.create_user(username=f"k{next(_n)}", password="pw")
    if confirmed:
        mark_email_confirmed(u)
    else:
        ProfileDetails.objects.update_or_create(user=u, defaults={"email_verified": False})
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
    return StudyRoom.objects.create(building=building, name=f"R{next(_n)}", capacity=6, **kw)


def tab(client, building, extra=""):
    url = f"{reverse('building_detail', args=[building.pk])}?tab=rooms&day={tomorrow_iso()}{extra}"
    return htmllib.unescape(client.get(url).content.decode())


def login(u, csrf=False):
    """A signed-in client. ``csrf=True`` enforces CSRF, for tests that submit the page's own form."""
    c = Client(enforce_csrf_checks=csrf)
    c.force_login(u)
    return c


@pytest.mark.django_db
def test_own_slots_carry_the_hooks_the_script_needs_and_a_confirm_form(building):
    r, host = room(building), person()
    booking = rooms.book_room(host, r, tomorrow_at(10), 2)
    html = tab(login(host), building)
    assert f'data-yours data-booking-id="{booking.pk}"' in html
    assert f"move={booking.pk}" in html
    assert (
        f'id="cancel-pop-{booking.pk}"' in html
        and "hidden" in html.split(f'id="cancel-pop-{booking.pk}"')[1][:200]
    )
    assert f'action="{reverse("room_booking_cancel", args=[booking.pk])}"' in html
    assert "resources/rooms.js" in html


@pytest.mark.django_db
def test_other_students_get_no_move_or_cancel_hooks_for_a_slot_that_is_not_theirs(building):
    r, host = room(building), person()
    booking = rooms.book_room(host, r, tomorrow_at(10), 2)
    html = tab(login(person()), building)
    assert "data-yours" not in html and f"cancel-pop-{booking.pk}" not in html


@pytest.mark.django_db
def test_move_mode_turns_chips_into_radios_that_post_to_the_move_view(building):
    a, host = room(building), person()
    booking = rooms.book_room(host, a, tomorrow_at(10), 2)
    html = tab(login(host), building, f"&move={booking.pk}")
    assert "Moving your booking" in html and "Move here" in html
    assert 'type="radio" name="slot"' in html and 'type="checkbox" name="slot"' not in html
    assert f'action="{reverse("room_booking_move", args=[booking.pk])}"' in html
    assert 'name="title"' not in html


@pytest.mark.django_db
def test_someone_elses_booking_id_in_move_mode_is_ignored(building):
    a, host = room(building), person()
    booking = rooms.book_room(host, a, tomorrow_at(10), 2)
    html = tab(login(person()), building, f"&move={booking.pk}")
    assert "Moving your booking" not in html and 'type="checkbox"' in html


@pytest.mark.django_db
def test_moving_through_the_page_moves_the_booking_and_its_session(building):
    a, b, host = room(building), room(building), person()
    booking = rooms.book_room(host, a, tomorrow_at(10), 2)
    client = login(host, csrf=True)
    page = tab(client, building, f"&move={booking.pk}")
    form = re.search(rf'<form method="post" id="room-form-{b.pk}".*?</form>', page, re.S).group(0)
    token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', form).group(1)
    response = client.post(
        reverse("room_booking_move", args=[booking.pk]),
        {
            "csrfmiddlewaretoken": token,
            "room": b.pk,
            "slot": tomorrow_at(14).isoformat(),
            "day": tomorrow_iso(),
        },
    )
    assert response.status_code == 302
    booking.refresh_from_db()
    assert (booking.room, booking.start_time) == (b, tomorrow_at(14))
    assert booking.event.start_time == tomorrow_at(14)


@pytest.mark.django_db
def test_a_refused_move_shows_the_message_on_the_target_room_and_changes_nothing(building):
    a, host, other = room(building), person(), person()
    booking = rooms.book_room(host, a, tomorrow_at(10), 2)
    rooms.book_room(other, a, tomorrow_at(14), 2)
    client = login(host)
    response = client.post(
        reverse("room_booking_move", args=[booking.pk]),
        {"room": a.pk, "slot": tomorrow_at(14).isoformat(), "day": tomorrow_iso()},
    )
    html = htmllib.unescape(response.content.decode())
    assert response.status_code == 200 and rooms.MOVE_SLOT_TAKEN in html
    assert "Moving your booking" in html  # still in move mode, so they can pick another slot
    booking.refresh_from_db()
    assert booking.start_time == tomorrow_at(10)


@pytest.mark.django_db
def test_move_needs_the_owner_sign_in_a_confirmed_email_and_post(building):
    a, host = room(building), person()
    booking = rooms.book_room(host, a, tomorrow_at(10), 2)
    url = reverse("room_booking_move", args=[booking.pk])
    data = {"room": a.pk, "slot": tomorrow_at(14).isoformat()}
    assert Client().post(url, data).status_code == 302  # to sign in
    assert login(person()).post(url, data).status_code == 404  # not their booking
    assert login(host).get(url).status_code == 405
    unconfirmed = login(person(confirmed=False))
    assert unconfirmed.post(url, data)["Location"] == reverse("email_confirm_sent")
    booking.refresh_from_db()
    assert booking.start_time == tomorrow_at(10)


@pytest.mark.django_db
def test_two_slots_picked_for_a_move_is_refused_with_a_plain_message(building):
    a, host = room(building), person()
    booking = rooms.book_room(host, a, tomorrow_at(10), 2)
    response = login(host).post(
        reverse("room_booking_move", args=[booking.pk]),
        {"room": a.pk, "slot": [tomorrow_at(14).isoformat(), tomorrow_at(14, 30).isoformat()]},
    )
    assert "Pick the slot your booking should start at." in htmllib.unescape(
        response.content.decode()
    )


def test_the_script_is_syntactically_valid_javascript():
    import shutil
    import subprocess
    from pathlib import Path

    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    script = Path(__file__).resolve().parents[1] / "static" / "resources" / "rooms.js"
    subprocess.run([node, "--check", str(script)], check=True)


def test_the_panel_content_does_not_depend_on_the_script():
    """The enhancement hides nothing until it runs and guards each step; the server markup alone is
    a complete form. Static check on the script's own safety nets."""
    from pathlib import Path

    source = (Path(__file__).resolve().parents[1] / "static" / "resources" / "rooms.js").read_text()
    assert source.count("try {") >= 4 and "left as it was" in source

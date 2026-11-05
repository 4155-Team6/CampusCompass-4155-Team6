"""Event.modified_at and the calendar feed's SEQUENCE / LAST-MODIFIED / DTSTAMP (Phase 16 v2).

``modified_at`` is null until the time, place or status of an event changes after creation; a title or
description edit never sets it. The feed turns it into a SEQUENCE that calendar apps can order.
"""

import itertools
import re
from datetime import time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from resources import demo_dates, rooms
from resources.accounts import mark_email_confirmed
from resources.calendar_feed import token_for
from resources.calendar_links import event_ics, event_sequence
from resources.events import archive_events_created_by, cancel_event
from resources.models import (
    Building,
    Club,
    Event,
    Resource,
    StudyRoom,
)

EASTERN = ZoneInfo("America/New_York")
User = get_user_model()
_n = itertools.count(1)


def person():
    u = User.objects.create_user(username=f"m{next(_n)}", password="pw")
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


def make_event(host, building, **kw):
    start = timezone.now() + timedelta(days=2)
    fields = dict(
        title="Study",
        created_by=host,
        event_type="study_group",
        building=building,
        location_detail="Room 1",
        start_time=start,
        end_time=start + timedelta(hours=1),
    )
    fields.update(kw)
    return Event.objects.create(**fields)


def reload(event):
    return Event.objects.get(pk=event.pk)


# --- modified_at: set in save(), only for time, place and status ----------------------


@pytest.mark.django_db
def test_a_new_event_has_no_modified_at_and_an_unchanged_save_keeps_it_null(building):
    event = make_event(person(), building)
    assert event.modified_at is None
    again = reload(event)
    again.save()
    assert reload(event).modified_at is None


@pytest.mark.django_db
@pytest.mark.parametrize(
    "field,value",
    [
        ("title", "New title"),
        ("description", "More"),
        ("capacity", 9),
        ("visibility", "friends_only"),
        ("course_tag", "ITSC"),
    ],
)
def test_an_edit_that_leaves_time_place_and_status_alone_does_not_set_it(building, field, value):
    event = reload(make_event(person(), building))
    setattr(event, field, value)
    event.save()
    assert reload(event).modified_at is None


@pytest.mark.django_db
def test_a_host_change_alone_does_not_set_it(building):
    event = reload(make_event(person(), building))
    event.created_by = person()
    event.save()
    assert reload(event).modified_at is None


def change(event, field):
    if field == "start_time":
        event.start_time += timedelta(hours=1)
    elif field == "end_time":
        event.end_time += timedelta(hours=1)
    elif field == "location_detail":
        event.location_detail = "Elsewhere"
    elif field == "building_id":
        event.building = Building.objects.create(
            name=f"Other {next(_n)}",
            campus_number="2",
            latitude=Decimal("35.3"),
            longitude=Decimal("-80.7"),
            building_type="academic",
        )
    elif field == "resource_id":
        event.resource = Resource.objects.create(
            name=f"Res {next(_n)}", latitude=Decimal("35.3"), longitude=Decimal("-80.7")
        )
    elif field == "status":
        event.status = Event.Status.CANCELLED


@pytest.mark.django_db
@pytest.mark.parametrize("field", Event.CALENDAR_FIELDS)
def test_each_calendar_field_sets_it(building, field):
    event = reload(make_event(person(), building))
    before = timezone.now()
    change(event, field)
    event.save()
    assert reload(event).modified_at >= before


@pytest.mark.django_db
def test_a_partial_save_of_a_calendar_field_still_stores_it(building):
    event = reload(make_event(person(), building))
    event.status = Event.Status.CANCELLED
    event.save(update_fields=["status"])
    assert reload(event).modified_at is not None


@pytest.mark.django_db
def test_each_change_is_strictly_later_even_in_the_same_second(building):
    event = reload(make_event(person(), building))
    seen = []
    for hours in (1, 2, 3, 4):
        event.start_time += timedelta(hours=hours)
        event.save()
        seen.append(int(reload(event).modified_at.timestamp()))
    assert seen == sorted(set(seen)) and len(seen) == 4


@pytest.mark.django_db
def test_a_create_through_a_fresh_instance_then_a_change_is_tracked(building):
    event = make_event(person(), building)  # the instance that created the row
    event.location_detail = "Moved"
    event.save()
    assert reload(event).modified_at is not None


@pytest.mark.django_db
def test_a_deferred_field_is_not_mistaken_for_a_change(building):
    event = Event.objects.defer("location_detail").get(pk=make_event(person(), building).pk)
    event.title = "x"
    event.save()
    assert reload(event).modified_at is None


# --- the paths that use queryset.update() ---------------------------------------------


@pytest.mark.django_db
def test_archiving_a_departing_officers_events_sets_modified_at(building):
    host = person()
    club = Club.objects.create(name="Chess", description="x", status="approved")
    event = make_event(host, building, club=club)
    archive_events_created_by(host, club)
    event.refresh_from_db()
    assert event.status == "archived" and event.modified_at is not None


@pytest.mark.django_db
def test_the_bump_expression_is_always_later_than_the_previous_value(building):
    event = make_event(person(), building)
    stamps = []
    for _ in range(3):
        Event.objects.filter(pk=event.pk).update(modified_at=Event.modified_bump())
        stamps.append(int(reload(event).modified_at.timestamp()))
    assert stamps == sorted(set(stamps))


@pytest.mark.django_db
def test_rolling_demo_dates_sets_modified_at():
    from django.core.management import call_command

    call_command("seed_demo", verbosity=0)
    assert not Event.objects.filter(modified_at__isnull=False).exists()
    moves = demo_dates.roll_dates(now=timezone.now() + timedelta(days=60))
    assert moves, "nothing rolled, so this test checked nothing"
    rolled = Event.objects.filter(modified_at__isnull=False).count()
    assert rolled == len([m for m in moves if m.kind == "event"])
    assert rolled > 0


@pytest.mark.django_db
def test_a_title_edit_through_a_form_that_drops_microseconds_is_not_a_move(building):
    event = reload(make_event(person(), building))
    event.start_time = event.start_time.replace(microsecond=0)
    event.end_time = event.end_time.replace(microsecond=0)
    event.title = "Same time to the second"
    event.save()
    assert reload(event).modified_at is None


# --- the feed ---------------------------------------------------------------------------


def feed(user):
    return (
        Client()
        .get(reverse("calendar_feed", args=[token_for(user)]))
        .content.decode()
        .replace("\r\n ", "")
    )


def field(body, event, name):
    block = body.split(f"UID:event-{event.pk}@campus-compass")[1].split("END:VEVENT")[0]
    return re.search(rf"^{name}:(.*)$", block, re.M).group(1).strip()


def book(host, building, title="Room session"):
    room = StudyRoom.objects.create(building=building, name=f"Pod {next(_n)}", capacity=6)
    start = (timezone.now() + timedelta(days=1)).astimezone(EASTERN)
    start = start.replace(hour=10, minute=0, second=0, microsecond=0)
    return rooms.book_room(host, room, start, 2, title=title)


@pytest.mark.django_db
def test_an_event_that_never_changed_has_sequence_zero_and_stable_stamps(building):
    host = person()
    event = book(host, building).event
    first, second = feed(host), feed(host)
    assert field(first, event, "SEQUENCE") == "0"
    for name in ("SEQUENCE", "DTSTAMP", "LAST-MODIFIED"):
        assert field(first, event, name) == field(second, event, name), name
    created = reload(event).created_at.strftime("%Y%m%dT%H%M%SZ")
    assert field(first, event, "DTSTAMP") == created == field(first, event, "LAST-MODIFIED")


@pytest.mark.django_db
def test_moving_a_room_session_raises_sequence_and_moves_the_stamps(building):
    host = person()
    booking = book(host, building)
    event = booking.event
    before = feed(host)
    rooms.move_booking(host, booking, booking.room, booking.start_time + timedelta(hours=3))
    after = feed(host)
    assert int(field(after, event, "SEQUENCE")) > int(field(before, event, "SEQUENCE"))
    assert field(after, event, "DTSTAMP") == field(after, event, "LAST-MODIFIED")
    assert field(after, event, "LAST-MODIFIED") != field(before, event, "LAST-MODIFIED")
    assert f"UID:event-{event.pk}@campus-compass" in after  # the UID does not change


@pytest.mark.django_db
def test_two_fetches_after_a_move_agree(building):
    host = person()
    booking = book(host, building)
    rooms.move_booking(host, booking, booking.room, booking.start_time + timedelta(hours=3))
    a, b = feed(host), feed(host)
    for name in ("SEQUENCE", "DTSTAMP", "LAST-MODIFIED"):
        assert field(a, booking.event, name) == field(b, booking.event, name)


@pytest.mark.django_db
def test_editing_only_the_title_keeps_the_sequence(building):
    host = person()
    event = book(host, building).event
    before = feed(host)
    fresh = reload(event)
    fresh.title = "A better title"
    fresh.description = "and a description"
    fresh.save()
    after = feed(host)
    assert "SUMMARY:A better title" in after
    for name in ("SEQUENCE", "DTSTAMP", "LAST-MODIFIED"):
        assert field(after, event, name) == field(before, event, name)


@pytest.mark.django_db
def test_moving_back_to_the_old_time_still_gives_a_higher_sequence_than_before(building):
    host = person()
    booking = book(host, building)
    event = booking.event
    original = booking.start_time
    seen = [int(field(feed(host), event, "SEQUENCE"))]
    for start in (original + timedelta(hours=3), original):  # away, then back
        booking = rooms.move_booking(host, booking, booking.room, start)
        seen.append(int(field(feed(host), event, "SEQUENCE")))
    assert seen[0] == 0 and seen[1] > seen[0] and seen[2] > seen[1]
    assert reload(event).start_time == original
    assert f"DTSTART;TZID=America/New_York:{original.astimezone(EASTERN):%Y%m%dT%H%M%S}" in feed(
        host
    )


@pytest.mark.django_db
def test_a_cancel_is_cancelled_with_a_higher_sequence(building):
    host = person()
    booking = book(host, building)
    event = booking.event
    rooms.move_booking(host, booking, booking.room, booking.start_time + timedelta(hours=3))
    moved = feed(host)
    cancel_event(actor=host, event=event)
    cancelled = feed(host)
    assert field(cancelled, event, "STATUS") == "CANCELLED"
    assert int(field(cancelled, event, "SEQUENCE")) > int(field(moved, event, "SEQUENCE")) > 0


@pytest.mark.django_db
def test_a_cancel_of_an_unchanged_event_beats_sequence_zero(building):
    host = person()
    event = book(host, building).event
    assert field(feed(host), event, "SEQUENCE") == "0"
    cancel_event(actor=host, event=event)
    assert int(field(feed(host), event, "SEQUENCE")) > 0


@pytest.mark.django_db
def test_null_modified_at_gives_zero_and_a_cancelled_null_gives_at_least_one(building):
    event = make_event(person(), building)
    assert event.modified_at is None and event_sequence(event) == 0
    cancelled = make_event(person(), building, status=Event.Status.CANCELLED)
    assert cancelled.modified_at is None and event_sequence(cancelled) == 1


@pytest.mark.django_db
def test_sequence_is_the_modified_at_timestamp_as_a_whole_number(building):
    event = reload(make_event(person(), building))
    event.location_detail = "Somewhere new"
    event.save()
    event = reload(event)
    assert event_sequence(event) == int(event.modified_at.timestamp())


@pytest.mark.django_db
def test_the_one_event_download_agrees_with_the_feed(building):
    host = person()
    booking = book(host, building)
    rooms.move_booking(host, booking, booking.room, booking.start_time + timedelta(hours=3))
    event = reload(booking.event)
    single = event_ics(event, event_url="https://x/e/1").replace("\r\n ", "")
    in_download = re.search(r"^SEQUENCE:(\d+)", single, re.M).group(1)
    assert in_download == field(feed(host), event, "SEQUENCE") != "0"
    assert f"UID:event-{event.pk}@campus-compass" in single


# --- the admin path -----------------------------------------------------------------------


@pytest.mark.django_db
def test_an_admin_edit_of_the_time_sets_it_and_a_title_edit_does_not(building):
    host = person()
    event = reload(make_event(host, building))
    admin = User.objects.create_superuser("root", "r@charlotte.edu", "pw")
    client = Client()
    client.force_login(admin)
    url = reverse("admin:resources_event_change", args=[event.pk])

    def local(moment):
        return (
            moment.astimezone(EASTERN).strftime("%Y-%m-%d"),
            moment.astimezone(EASTERN).strftime("%H:%M:%S"),
        )

    def post(**over):
        current = reload(event)
        data = {
            "title": current.title,
            "description": "",
            "event_type": "study_group",
            "building": current.building_id,
            "location_detail": current.location_detail,
            "start_time_0": local(current.start_time)[0],
            "start_time_1": local(current.start_time)[1],
            "end_time_0": local(current.end_time)[0],
            "end_time_1": local(current.end_time)[1],
            "waitlist_cap": 0,
            "status": current.status,
            "meeting_mode": "in_person",
            "visibility": "open",
            "course_tag": "",
            "external_link": "",
            "created_by": host.pk,
        }
        data.update(over)
        return client.post(url, data)

    assert post(title="Retitled").status_code == 302
    assert reload(event).modified_at is None
    assert post(location_detail="Down the hall").status_code == 302
    assert reload(event).modified_at is not None
    stamp = reload(event).modified_at
    assert post(status="cancelled").status_code == 302
    assert reload(event).modified_at > stamp

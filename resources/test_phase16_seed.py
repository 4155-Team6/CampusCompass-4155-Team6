"""Phase 16 step 6: the demo study rooms and bookings in the seed."""

from datetime import datetime, time, timedelta
from io import StringIO
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command

from resources import rooms
from resources.models import Building, RoomBooking, StudyRoom
from resources.seed_demo_rooms import DEMO_BOOKINGS, DEMO_ROOMS, seed_study_rooms

EASTERN = ZoneInfo("America/New_York")
User = get_user_model()
NOW = datetime(2027, 1, 11, 8, 0, tzinfo=EASTERN)


def command():
    return SimpleNamespace(stdout=StringIO())


@pytest.fixture
def seeded_buildings(db):
    for name in {row[0] for row in DEMO_ROOMS}:
        Building.objects.create(
            name=name,
            campus_number="0001",
            latitude=35.3,
            longitude=-80.7,
            building_type="academic",
            typical_open_time=time(7),
            typical_close_time=time(22),
        )


@pytest.fixture
def students(db):
    return {
        f"test-000{n}": User.objects.create_user(username=f"test-000{n}", password="pw")
        for n in (1, 2, 3)
    }


def test_the_seed_rows_never_overlap_within_a_room_whatever_the_day():
    by_room = {}
    for room, _day, hour, minute, slots, _student in DEMO_BOOKINGS:
        start = hour * 60 + minute
        by_room.setdefault(room, []).append((start, start + slots * 30))
    for room, spans in by_room.items():
        spans.sort()
        assert all(a[1] <= b[0] for a, b in zip(spans, spans[1:], strict=False)), room
    assert {room for room in by_room} <= {row[1] for row in DEMO_ROOMS}


@pytest.mark.django_db
def test_about_ten_demo_rooms_in_atkins_and_a_few_elsewhere(seeded_buildings, students):
    seed_study_rooms(command(), students, NOW)
    assert StudyRoom.objects.filter(building__name="Atkins").count() == 10
    assert StudyRoom.objects.exclude(building__name="Atkins").count() == 4
    assert set(StudyRoom.objects.values_list("is_demo", flat=True)) == {True}
    assert all(
        name.startswith("Demo ") for name in StudyRoom.objects.values_list("name", flat=True)
    )


@pytest.mark.django_db
def test_every_demo_booking_is_marked_demo_and_inside_the_buildings_hours(
    seeded_buildings, students
):
    seed_study_rooms(command(), students, NOW)
    bookings = list(RoomBooking.objects.select_related("room__building"))
    assert len(bookings) == len(DEMO_BOOKINGS)
    assert all(b.is_demo and b.status == "confirmed" for b in bookings)
    for booking in bookings:
        local = booking.start_time.astimezone(EASTERN)
        slots = rooms.slots_for_day(booking.room.building, local.date()).slots
        assert booking.start_time in {s.start for s in slots}, booking


@pytest.mark.django_db
def test_running_the_seed_twice_makes_no_duplicates(seeded_buildings, students):
    seed_study_rooms(command(), students, NOW)
    first = (StudyRoom.objects.count(), RoomBooking.objects.count())
    ids = set(RoomBooking.objects.values_list("pk", flat=True))
    seed_study_rooms(command(), students, NOW)
    assert (StudyRoom.objects.count(), RoomBooking.objects.count()) == first
    assert set(RoomBooking.objects.values_list("pk", flat=True)) == ids


@pytest.mark.django_db
def test_a_later_run_moves_the_bookings_forward_without_duplicating(seeded_buildings, students):
    seed_study_rooms(command(), students, NOW)
    ids = set(RoomBooking.objects.values_list("pk", flat=True))
    later = NOW + timedelta(days=3)
    seed_study_rooms(command(), students, later)
    assert set(RoomBooking.objects.values_list("pk", flat=True)) == ids
    today = later.astimezone(EASTERN).date()
    days = {b.start_time.astimezone(EASTERN).date() for b in RoomBooking.objects.all()}
    assert min(days) == today and max(days) == today + timedelta(days=2)


@pytest.mark.django_db
def test_rerun_edits_a_changed_room_back_and_keeps_staff_edits_to_other_rooms(
    seeded_buildings, students
):
    seed_study_rooms(command(), students, NOW)
    room = StudyRoom.objects.get(name="Demo Study Room A1")
    room.capacity = 99
    room.save()
    seed_study_rooms(command(), students, NOW)
    room.refresh_from_db()
    assert room.capacity == 4
    assert StudyRoom.objects.count() == len(DEMO_ROOMS)


@pytest.mark.django_db
def test_a_students_own_booking_in_a_demo_room_is_never_moved_or_blocks_the_seed(
    seeded_buildings, students
):
    seed_study_rooms(command(), students, NOW)
    room = StudyRoom.objects.get(name="Demo Study Room B2")
    outsider = User.objects.create_user(username="real-student", password="pw")
    # Booked by a student, on the day the seed will move B2's demo booking onto.
    later = NOW + timedelta(days=2)
    start = datetime.combine(
        later.astimezone(EASTERN).date() + timedelta(days=1), time(12), EASTERN
    )
    own = rooms.book_room(outsider, room, start, 2, now=NOW)
    seed_study_rooms(command(), students, later)  # must not raise
    own.refresh_from_db()
    assert (own.user, own.start_time, own.status) == (outsider, start, "confirmed")


@pytest.mark.django_db
def test_a_building_the_seed_does_not_have_is_skipped_and_said(students):
    out = command()
    seed_study_rooms(out, students, NOW)
    assert StudyRoom.objects.count() == 0
    assert "no building called Atkins" in out.stdout.getvalue()


@pytest.mark.django_db
def test_no_demo_students_means_rooms_but_no_bookings(seeded_buildings):
    seed_study_rooms(command(), {}, NOW)
    assert StudyRoom.objects.count() == len(DEMO_ROOMS)
    assert RoomBooking.objects.count() == 0


@pytest.mark.django_db
def test_seed_demo_loads_the_rooms_and_is_repeatable():
    call_command("seed_demo", stdout=StringIO())
    first = (StudyRoom.objects.count(), RoomBooking.objects.count())
    assert first[0] == len(DEMO_ROOMS) and first[1] > 0
    call_command("seed_demo", stdout=StringIO())
    assert (StudyRoom.objects.count(), RoomBooking.objects.count()) == first
    atkins = StudyRoom.objects.filter(building__name="Atkins", is_demo=True)
    assert atkins.count() == 10


@pytest.mark.django_db
def test_the_admin_labels_demo_rooms_and_bookings(client, seeded_buildings, students):
    from django.urls import reverse

    seed_study_rooms(command(), students, NOW)
    client.force_login(User.objects.create_superuser("root", "r@charlotte.edu", "pw"))
    label = "Demo reservation (not an official booking)"
    for name in ("studyroom", "roombooking"):
        html = client.get(reverse(f"admin:resources_{name}_changelist")).content.decode()
        assert label in html, name
    real = StudyRoom.objects.create(
        building=Building.objects.first(), name="Real room", capacity=2, is_demo=False
    )
    html = client.get(reverse("admin:resources_studyroom_changelist")).content.decode()
    assert html.count(label) == len(DEMO_ROOMS) and real.name in html


@pytest.mark.django_db
def test_each_demo_booking_has_one_demo_session_that_follows_it_when_rebased(
    seeded_buildings, students
):
    from resources.models import Event, EventRegistration

    seed_study_rooms(command(), students, NOW)
    assert Event.objects.count() == len(DEMO_BOOKINGS)
    ids = set(Event.objects.values_list("pk", flat=True))
    for booking in RoomBooking.objects.select_related("event"):
        assert booking.event.title.startswith("Demo: ") and booking.event.created_by == booking.user
        assert (
            EventRegistration.objects.get(event=booking.event, user=booking.user).status
            == "registered"
        )
    seed_study_rooms(command(), students, NOW + timedelta(days=3))
    assert set(Event.objects.values_list("pk", flat=True)) == ids  # no duplicates
    for booking in RoomBooking.objects.select_related("event"):
        assert (booking.event.start_time, booking.event.end_time) == (
            booking.start_time,
            booking.end_time,
        )

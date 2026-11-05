"""Phase 16 step 1: study room models, the overlap constraint and the admin."""

import itertools
from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db import IntegrityError, transaction
from django.urls import Resolver404, resolve, reverse

from resources.models import Building, RoomBlock, RoomBooking, StudyRoom

EASTERN = ZoneInfo("America/New_York")
User = get_user_model()
_names = itertools.count(1)


def make_building():
    return Building.objects.create(
        name=f"Hall {next(_names)}",
        campus_number="0001",
        latitude=Decimal("35.305808"),
        longitude=Decimal("-80.732184"),
        building_type="academic",
    )


def make_room(building=None, **overrides):
    fields = {
        "building": building or make_building(),
        "name": f"Room {next(_names)}",
        "capacity": 4,
    }
    fields.update(overrides)
    return StudyRoom.objects.create(**fields)


def make_user(**overrides):
    return User.objects.create_user(username=f"u{next(_names)}", password="pw", **overrides)


def book(room, user, start, minutes=30, status="confirmed"):
    return RoomBooking.objects.create(
        room=room,
        user=user,
        start_time=start,
        end_time=start + timedelta(minutes=minutes),
        status=status,
    )


START = datetime(2027, 1, 12, 10, 0, tzinfo=EASTERN)


@pytest.mark.django_db
def test_back_to_back_bookings_of_one_room_are_allowed():
    room, user = make_room(), make_user()
    book(room, user, START)
    book(room, user, START + timedelta(minutes=30))
    assert RoomBooking.objects.count() == 2


@pytest.mark.django_db
def test_overlapping_confirmed_bookings_are_refused_by_the_database():
    room, user = make_room(), make_user()
    book(room, user, START, minutes=60)
    with pytest.raises(IntegrityError), transaction.atomic():
        book(room, make_user(), START + timedelta(minutes=30))


@pytest.mark.django_db
def test_same_time_in_a_different_room_is_allowed():
    user = make_user()
    book(make_room(), user, START)
    book(make_room(), user, START)
    assert RoomBooking.objects.count() == 2


@pytest.mark.django_db
def test_a_cancelled_booking_does_not_hold_its_slot():
    room, user = make_room(), make_user()
    book(room, user, START, status="cancelled")
    book(room, user, START)
    assert RoomBooking.objects.filter(status="confirmed").count() == 1


@pytest.mark.django_db
def test_end_must_be_after_start():
    room, user = make_room(), make_user()
    with pytest.raises(IntegrityError), transaction.atomic():
        RoomBooking.objects.create(room=room, user=user, start_time=START, end_time=START)
    with pytest.raises(IntegrityError), transaction.atomic():
        RoomBlock.objects.create(room=room, start_time=START, end_time=START, reason="x")


@pytest.mark.django_db
def test_room_names_are_unique_within_a_building():
    building = make_building()
    make_room(building, name="Study 1")
    with pytest.raises(IntegrityError), transaction.atomic():
        make_room(building, name="Study 1")
    make_room(make_building(), name="Study 1")


@pytest.mark.django_db
def test_demo_flag_defaults_to_false():
    room = make_room()
    assert room.is_demo is False
    assert book(room, make_user(), START).is_demo is False


# --- admin ---------------------------------------------------------------------


def staff_with(*codenames):
    user = make_user(is_staff=True)
    user.user_permissions.set(Permission.objects.filter(codename__in=codenames))
    return user


@pytest.mark.django_db
def test_staff_can_create_a_room_and_a_block_in_the_admin(client):
    building = make_building()
    client.force_login(
        staff_with("add_studyroom", "view_studyroom", "add_roomblock", "view_roomblock")
    )
    response = client.post(
        reverse("admin:resources_studyroom_add"),
        {
            "building": building.pk,
            "name": "Study 4",
            "floor": "2",
            "capacity": 6,
            "is_active": "on",
        },
    )
    assert response.status_code == 302
    room = StudyRoom.objects.get(name="Study 4")
    assert (room.building, room.capacity, room.is_demo) == (building, 6, False)

    response = client.post(
        reverse("admin:resources_roomblock_add"),
        {
            "room": room.pk,
            "start_time_0": "2027-01-12",
            "start_time_1": "10:00:00",
            "end_time_0": "2027-01-12",
            "end_time_1": "12:00:00",
            "reason": "Projector repair",
        },
    )
    assert response.status_code == 302
    assert RoomBlock.objects.get().reason == "Projector repair"


@pytest.mark.django_db
def test_a_student_cannot_create_a_room_in_the_admin(client):
    building = make_building()
    client.force_login(make_user())
    response = client.post(
        reverse("admin:resources_studyroom_add"),
        {"building": building.pk, "name": "Sneaky", "capacity": 4},
    )
    assert response.status_code == 302
    assert "/admin/login/" in response["Location"]
    assert not StudyRoom.objects.exists()


@pytest.mark.django_db
def test_staff_without_the_permission_cannot_create_a_room(client):
    client.force_login(staff_with("view_studyroom"))
    response = client.post(reverse("admin:resources_studyroom_add"), {"name": "x"})
    assert response.status_code == 403
    assert not StudyRoom.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "path", ["/rooms/new/", "/rooms/add/", "/study-rooms/new/", "/rooms/1/edit/"]
)
def test_there_is_no_student_url_to_create_or_edit_a_room(client, path):
    client.force_login(make_user())
    for method in (client.get, client.post):
        assert method(path).status_code == 404


def test_no_url_name_creates_or_edits_a_room():
    from resources.urls import urlpatterns

    names = {getattr(p, "name", "") or "" for p in urlpatterns}
    assert not {n for n in names if "room" in n and ("create" in n or "edit" in n or "new" in n)}
    with pytest.raises(Resolver404):
        resolve("/rooms/new/")


@pytest.mark.django_db
def test_booking_admin_is_read_only_even_for_a_superuser(client):
    admin_user = User.objects.create_superuser("root", "r@charlotte.edu", "pw")
    booking = book(make_room(), make_user(), START)
    client.force_login(admin_user)
    assert client.get(reverse("admin:resources_roombooking_changelist")).status_code == 200
    assert client.get(reverse("admin:resources_roombooking_add")).status_code == 403
    assert (
        client.post(reverse("admin:resources_roombooking_delete", args=[booking.pk])).status_code
        == 403
    )

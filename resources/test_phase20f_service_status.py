"""Phase 20f B: a building with no published door schedule (Belk Gymnasium and the others in
SEEDED_NOT_ON_ACCESS_PAGE that have typical hours) shows its own service hours (Open now, Closed,
Reservation only) instead of "Restricted". Only a building with a published door schedule says
"Restricted"."""

from datetime import date, datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.urls import reverse
from django.utils import timezone

from resources.access_schedule_data import FACILITY_HOURS
from resources.models import Building, BuildingAccessWindow, CalendarPeriod, Resource
from resources.resource_page import building_access
from resources.seed_demo_data import BUILDINGS
from resources.service_status import service_payload, service_status
from resources.tests import _map_payload_from

pytestmark = pytest.mark.django_db
EASTERN = ZoneInfo("America/New_York")


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def at(month, day, hour, minute=0):
    return datetime(2026, month, day, hour, minute, tzinfo=EASTERN)


def seeded(name, **overrides):
    row = next(b for b in BUILDINGS if b["name"] == name)
    fields = {
        "name": name,
        "campus_number": row["campus_number"],
        "latitude": Decimal(str(row["latitude"])),
        "longitude": Decimal(str(row["longitude"])),
        "building_type": row["building_type"],
        "hours": row.get("hours", ""),
        "typical_open_time": (
            time.fromisoformat(row["typical_open_time"]) if row.get("typical_open_time") else None
        ),
        "typical_close_time": (
            time.fromisoformat(row["typical_close_time"]) if row.get("typical_close_time") else None
        ),
        "access_schedule_status": "own_page",
    }
    fields.update(overrides)
    return Building.objects.create(**fields)


@pytest.fixture
def belk():
    return seeded("Belk Gymnasium")


@pytest.fixture
def frozen_now(monkeypatch):
    def freeze(moment):
        monkeypatch.setattr(timezone, "now", lambda: moment)

    return freeze


# --- Belk at the three times the task names ----------------------------------------------------


def test_belk_is_open_now_at_7pm_on_a_thursday(belk):
    status = service_status(belk, at(10, 8, 19))  # Thursday 8 Oct, 7 PM: weight room 4-8 PM
    assert (status["state"], status["label"]) == ("open", "Open now")


def test_belk_is_closed_after_8pm_on_a_thursday(belk):
    assert service_status(belk, at(10, 8, 21))["label"] == "Closed"
    assert service_status(belk, at(10, 8, 9))["label"] == "Closed"


def test_belk_is_reservation_only_on_a_saturday(belk):
    assert date(2026, 10, 10).weekday() == 5
    assert service_status(belk, at(10, 10, 12))["label"] == "Reservation only"
    assert service_status(belk, at(10, 11, 12))["label"] == "Reservation only"  # Sunday


def test_belk_is_reservation_only_during_fall_break(belk):
    # Monday 12 Oct is a weekday with a walk-in window, but the whole break is reservation only.
    assert service_status(belk, at(10, 12, 17))["label"] == "Reservation only"
    assert service_status(belk, at(11, 26, 17))["label"] == "Reservation only"  # Thanksgiving


def test_the_word_restricted_never_appears_for_belk(belk, client, frozen_now):
    resource = Resource.objects.create(
        name="Belk weight room", building=belk, latitude=belk.latitude, longitude=belk.longitude
    )
    for moment in (at(10, 8, 19), at(10, 8, 22), at(10, 10, 12), at(10, 12, 17), at(10, 8, 3)):
        frozen_now(moment)
        pages = [
            client.get(reverse("building_detail", args=[belk.pk])),
            client.get(reverse("building_detail", args=[belk.pk]) + "?tab=hours"),
            client.get(reverse("resource_detail", args=[resource.pk]) + "?tab=hours"),
            client.get(reverse("map")),
        ]
        for response in pages:
            assert "Restricted" not in response.content.decode(), moment


# --- where it shows ------------------------------------------------------------------------------


def test_the_pages_say_hours_not_access_and_carry_the_service_label(belk, client, frozen_now):
    frozen_now(at(10, 8, 19))
    html = client.get(reverse("building_detail", args=[belk.pk]) + "?tab=hours").content.decode()
    assert "<strong>Hours:</strong>" in html and "Open now" in html
    assert "<strong>Access:</strong>" not in html
    assert "The facility's own hours, not door access." in html
    assert "4:00 PM to 8:00 PM" in html  # today's walk-in window, from the facility's own hours


def test_building_access_marks_the_kind(belk):
    service = building_access(belk, at(10, 8, 19))
    assert (service["kind"], service["heading"], service["label"]) == (
        "service",
        "Hours",
        "Open now",
    )


def test_the_map_payload_carries_service_for_belk_and_null_for_others(belk, client, frozen_now):
    other = Building.objects.create(
        name="Plain Hall", campus_number="1", latitude=Decimal("35.3"), longitude=Decimal("-80.7")
    )
    frozen_now(at(10, 10, 12))
    payload = _map_payload_from(client.get(reverse("map")))
    rows = {b["name"]: b for b in payload["buildings"]}
    assert rows["Belk Gymnasium"]["service"] == {
        "state": "reservation_only",
        "label": "Reservation only",
        "tone": "food",
        "windows": [],
    }
    assert rows["Plain Hall"]["service"] is None and other.name == "Plain Hall"


def test_service_payload_formats_times_and_passes_none_through(belk):
    assert service_payload(None) is None
    payload = service_payload(service_status(belk, at(10, 8, 19)))
    assert payload["windows"] == [{"start": "16:00", "end": "20:00"}]


# --- who is and is not affected -------------------------------------------------------------------


AFFECTED = [
    "Atkins",
    "Belk Gymnasium",
    "Cone University Center",
    "Barnhardt Student Activity Center",
    "Prospector",
]


@pytest.mark.parametrize("name", AFFECTED)
def test_every_building_that_used_to_say_restricted_now_says_closed_overnight(name):
    building = seeded(name)
    assert service_status(building, at(10, 8, 3))["label"] == "Closed"
    # The old fallback would have said Restricted here: that is what changed.
    from resources.access import access_now

    assert access_now(building, at(10, 8, 3)).level == "restricted"


@pytest.mark.parametrize(
    "name",
    ["Cato Hall", "Kennedy", "Robinson Hall", "Hickory", "Cedar", "University Recreation Center"],
)
def test_a_building_with_no_typical_hours_is_left_alone(name):
    building = seeded(name)
    assert service_status(building, at(10, 8, 3)) is None


def test_the_buildings_changed_are_exactly_those_with_typical_hours_and_service_hours():
    from resources import service_hours_data
    from resources.access_schedule_data import SEEDED_NOT_ON_ACCESS_PAGE

    changed = [
        b["name"]
        for b in BUILDINGS
        if b["name"] in SEEDED_NOT_ON_ACCESS_PAGE
        and b["name"] in service_hours_data.FACILITY_HOURS
        and b.get("typical_open_time")
        and b.get("typical_close_time")
    ]
    assert sorted(changed) == sorted(AFFECTED)


def test_a_building_with_a_published_door_schedule_still_says_restricted():
    CalendarPeriod.objects.all().delete()
    building = seeded("Belk Gymnasium", access_schedule_status="published")
    for schedule in ("term", "break"):
        BuildingAccessWindow.objects.create(
            building=building,
            schedule_type=schedule,
            day_type="weekday",
            start_time=time(7),
            end_time=time(19),
            access_level="open",
        )
    assert service_status(building, at(10, 8, 23)) is None
    assert building_access(building, at(10, 8, 23))["label"] == "Restricted"
    assert building_access(building, at(10, 8, 23))["kind"] == "door"


# --- Belk's hours text, reconciled -----------------------------------------------------------------


def test_belks_note_matches_the_weight_room_hours_and_keeps_courts_as_a_note():
    note = next(r for r in FACILITY_HOURS if r["seed_name"] == "Belk Gymnasium")["note"]
    belk_row = next(b for b in BUILDINGS if b["name"] == "Belk Gymnasium")
    assert "Mon-Fri 7-11 AM" not in note and "Weight room Mon-Fri 4-8 PM" in note
    assert "Courts Mon-Thu 4-10 PM" in note and "Aquatics" in note
    assert belk_row["hours"].startswith("Weight room Mon–Fri 4pm–8pm")
    assert (belk_row["typical_open_time"], belk_row["typical_close_time"]) == ("16:00", "20:00")
    assert len(note) <= 500

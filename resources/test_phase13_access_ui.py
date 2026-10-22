"""Phase 13 task 5 (Group B): building door access on the building page, and that the building
page, the resource page and the map answer from the same access result.

Rebased onto the 19c/19e redesigns: the map panel, hover card and resource page already show
access (``test_phase19c_resource_page.py``, ``test_phase19e_explore.py``), and ``access_display``
was folded into ``resource_page.building_access`` so there is one door-access function. Group A's
rules (``resources/access.py``, ``test_phase13_access.py``) are not re-tested here.

All instants are 2026, America/New_York. The "term building" matches Group A's fixture: weekday
open 07:00-19:30, then 49er ID until 22:00, no weekend windows, and break weekday 49er ID
07:00-18:00.
"""

import itertools
from datetime import date, datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.urls import reverse
from django.utils import timezone

from resources.models import Building, BuildingAccessWindow, CalendarPeriod, Resource
from resources.resource_page import building_access
from resources.tests import _PLAIN_STATIC_STORAGE, _map_payload_from

EASTERN = ZoneInfo("America/New_York")
_names = itertools.count(1)


def at(month, day, hour=12, minute=0):
    return datetime(2026, month, day, hour, minute, tzinfo=EASTERN)


def make_building(**overrides):
    fields = {
        "name": f"Access UI building {next(_names)}",
        "campus_number": "0001",
        "latitude": Decimal("35.305808"),
        "longitude": Decimal("-80.732184"),
        "building_type": "academic",
    }
    fields.update(overrides)
    return Building.objects.create(**fields)


def add_window(building, schedule, day, start, end, level, note=""):
    return BuildingAccessWindow.objects.create(
        building=building,
        schedule_type=schedule,
        day_type=day,
        start_time=start,
        end_time=end,
        access_level=level,
        note=note,
    )


@pytest.fixture
def periods(db):
    CalendarPeriod.objects.create(
        name="Labor Day", kind="holiday", start_date=date(2026, 9, 7), end_date=date(2026, 9, 7)
    )
    CalendarPeriod.objects.create(
        name="Student Recess",
        kind="break",
        start_date=date(2026, 10, 12),
        end_date=date(2026, 10, 13),
        unconfirmed=True,
    )
    CalendarPeriod.objects.create(
        name="Thanksgiving no classes",
        kind="break",
        start_date=date(2026, 11, 25),
        end_date=date(2026, 11, 28),
    )
    CalendarPeriod.objects.create(
        name="Thanksgiving closed",
        kind="holiday",
        start_date=date(2026, 11, 26),
        end_date=date(2026, 11, 27),
    )


@pytest.fixture
def term_building(periods):
    building = make_building(
        access_schedule_status="published",
        access_source_url="https://safetyandsecurity.charlotte.edu/building-access-schedules/",
    )
    add_window(building, "term", "weekday", time(7), time(19, 30), "open")
    add_window(building, "term", "weekday", time(19, 30), time(22), "id_required")
    add_window(building, "break", "weekday", time(7), time(18), "id_required")
    return building


def display(building, moment):
    return building_access(building, moment)


@pytest.fixture
def frozen_now(monkeypatch):
    """Pin ``timezone.now`` (used by map_payload and the detail views)."""

    def freeze(moment):
        monkeypatch.setattr(timezone, "now", lambda: moment)

    return freeze


# ---------------------------------------------------------------------------
# building_access
# ---------------------------------------------------------------------------


def test_open_building_is_labelled_access_with_published_windows(term_building):
    shown = display(term_building, at(10, 20, 12))
    assert (shown["level"], shown["label"], shown["tone"]) == ("open", "Open to all", "rest")
    assert shown["changes_soon"] is False and shown["context"] == ""
    # Clock times come only from published windows.
    assert [(w["label"], w["start"], w["end"]) for w in shown["windows"]] == [
        ("Open to all", time(7), time(19, 30)),
        ("49er ID required", time(19, 30), time(22)),
    ]


def test_8pm_weekday_reads_49er_id_required_not_closed(term_building):
    shown = display(term_building, at(10, 20, 20))
    assert shown["label"] == "49er ID required"
    assert "closed" not in " ".join(str(v) for v in shown.values()).lower()


def test_changes_soon_is_flagged_with_the_next_change(term_building):
    shown = display(term_building, at(10, 20, 19, 10))
    assert shown["changes_soon"] is True and shown["next_change_at"].hour == 19
    assert display(term_building, at(10, 20, 18, 59))["changes_soon"] is False


def test_restricted_after_hours(term_building):
    assert display(term_building, at(10, 20, 22, 30))["label"] == "Restricted"


def test_break_schedule_applies_and_is_named(term_building):
    shown = display(term_building, at(11, 25, 12))
    assert shown["level"] == "id_required"
    assert shown["context"] == "Thanksgiving no classes schedule."


def test_unconfirmed_break_is_labelled_as_assumed(term_building):
    shown = display(term_building, at(10, 13, 12))
    assert shown["level"] == "id_required"
    assert "Student Recess" in shown["context"] and "does not confirm" in shown["context"]


def test_holiday_reads_restricted_for_every_building(term_building):
    typical_only = make_building(typical_open_time=time(8), typical_close_time=time(17))
    for building in (term_building, typical_only):
        shown = display(building, at(9, 7, 12))
        assert shown["label"] == "Restricted"
        assert shown["context"] == "Labor Day: every building is restricted."


def test_window_note_is_kept(periods):
    building = make_building()
    add_window(building, "term", "weekday", time(9), time(17), "open", note="closed noon to 1pm")
    shown = display(building, at(10, 20, 10))
    assert shown["note"] == "closed noon to 1pm"
    assert shown["windows"][0]["note"] == "closed noon to 1pm"


def test_typical_hours_fallback_shows_the_level_without_clock_times(periods):
    building = make_building(typical_open_time=time(7, 17), typical_close_time=time(22, 43))
    for moment in (at(10, 20, 12), at(10, 20, 22, 20), at(10, 20, 23)):
        shown = display(building, moment)
        assert shown["label"]
        assert shown["windows"] == [] and shown["next_change_at"] is None
        for fragment in ("7:17", "07:17", "22:43", "10:43"):
            assert fragment not in " ".join(str(v) for v in shown.values())


def test_unknown_access_is_never_restricted(periods):
    unknown = make_building()
    shown = display(unknown, at(10, 20, 12))
    assert shown["label"] is None and shown["level"] is None
    assert shown["schedule_status"] != "Restricted"
    not_published = make_building(access_schedule_status="not_published")
    assert display(not_published, at(10, 20, 12))["schedule_status"] == (
        "Access schedule not published"
    )


# ---------------------------------------------------------------------------
# Building page
# ---------------------------------------------------------------------------


@_PLAIN_STATIC_STORAGE
def test_building_page_shows_access_with_source(term_building, client, frozen_now):
    frozen_now(at(10, 20, 20))
    url = reverse("building_detail", args=[term_building.pk]) + "?tab=hours"
    content = client.get(url).content.decode()
    assert "<strong>Access:</strong>" in content
    assert "49er ID required" in content
    assert "Door access, not service hours." in content
    assert term_building.access_source_url in content
    assert "7:00 AM to 7:30 PM" in content  # clock times from a published window


@_PLAIN_STATIC_STORAGE
def test_building_page_never_labels_access_as_hours(term_building, client, frozen_now):
    frozen_now(at(10, 20, 20))
    url = reverse("building_detail", args=[term_building.pk]) + "?tab=hours"
    content = client.get(url).content.decode()
    block = content[content.index("cc-access-card") :]
    block = block[: block.index("</div>")]
    assert "Hours" not in block and "hours:" not in block.lower().replace("service hours", "")


@_PLAIN_STATIC_STORAGE
def test_building_page_changes_soon(term_building, client, frozen_now):
    frozen_now(at(10, 20, 19, 10))
    content = client.get(reverse("building_detail", args=[term_building.pk])).content.decode()
    assert "Changes soon" in content


@_PLAIN_STATIC_STORAGE
def test_typical_only_building_page_never_shows_its_typical_times(periods, client, frozen_now):
    building = make_building(typical_open_time=time(7, 17), typical_close_time=time(22, 43))
    frozen_now(at(10, 20, 22, 20))  # changes soon, so every label is on the page
    content = client.get(reverse("building_detail", args=[building.pk])).content.decode()
    assert "Open to all" in content and "Changes soon" in content
    for fragment in ("7:17", "07:17", "22:43", "10:43", "10:43 PM", "7:17 AM"):
        assert fragment not in content


@_PLAIN_STATIC_STORAGE
def test_not_published_building_page_says_so(periods, client):
    building = make_building(access_schedule_status="not_published")
    content = client.get(reverse("building_detail", args=[building.pk])).content.decode()
    assert "Access schedule not published" in content


@_PLAIN_STATIC_STORAGE
def test_the_private_facility_hours_note_is_on_no_page_or_payload(term_building, client):
    term_building.facility_hours_note = "PRIVATE-FACILITY-NOTE"
    term_building.save()
    resource = Resource.objects.create(
        name="Note lounge",
        building=term_building,
        latitude=term_building.latitude,
        longitude=term_building.longitude,
    )
    pages = [
        client.get(reverse("building_detail", args=[term_building.pk])),
        client.get(reverse("resource_detail", args=[resource.pk]) + "?tab=hours"),
        client.get(reverse("map")),
    ]
    for response in pages:
        assert "PRIVATE-FACILITY-NOTE" not in response.content.decode()


# ---------------------------------------------------------------------------
# One answer everywhere
# ---------------------------------------------------------------------------


@_PLAIN_STATIC_STORAGE
@pytest.mark.parametrize(
    "moment, label",
    [
        (at(10, 20, 12), "Open to all"),
        (at(10, 20, 20), "49er ID required"),
        (at(10, 20, 23), "Restricted"),
    ],
)
def test_building_page_resource_page_and_map_use_the_same_access_result(
    term_building, client, frozen_now, moment, label
):
    frozen_now(moment)
    resource = Resource.objects.create(
        name="Same answer lounge",
        building=term_building,
        latitude=term_building.latitude,
        longitude=term_building.longitude,
    )
    building_page = client.get(reverse("building_detail", args=[term_building.pk])).content.decode()
    resource_page = client.get(
        reverse("resource_detail", args=[resource.pk]) + "?tab=hours"
    ).content.decode()
    payload = _map_payload_from(client.get(reverse("map")))
    entry = next(b for b in payload["buildings"] if b["id"] == term_building.id)
    level = building_access(term_building, moment)["level"]
    assert label in building_page and label in resource_page
    assert entry["access"]["level"] == level
    assert building_access.__module__ == "resources.resource_page"


def test_there_is_one_door_access_function():
    """access_display was folded into resource_page.building_access."""
    from pathlib import Path

    from django.conf import settings

    assert not (Path(settings.BASE_DIR) / "resources" / "access_display.py").exists()
    for path in (Path(settings.BASE_DIR) / "resources").glob("*.py"):
        if path.name.startswith("test_"):
            continue
        assert "access_display" not in path.read_text("utf-8"), path.name

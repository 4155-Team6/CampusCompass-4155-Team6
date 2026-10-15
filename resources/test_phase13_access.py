"""Group A, Phase 13 tasks 2-4 (docs/pipeline/group-a/09-phase11-13-group-a-plan.md):
building access windows, calendar periods, access_now and Near Me wiring.
Its own file so it does not conflict with tests.py."""

import itertools
from datetime import date, time
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.urls import reverse

from resources.models import Building, BuildingAccessWindow, CalendarPeriod

EASTERN = ZoneInfo("America/New_York")
_names = itertools.count(1)


def make_building(**overrides):
    fields = {
        "name": f"Building {next(_names)}",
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


# --- T13 models ----------------------------------------------------------------


@pytest.mark.django_db
def test_overlapping_windows_fail_full_clean_but_adjacent_ones_pass():
    building = make_building()
    add_window(building, "term", "weekday", time(7), time(19, 30), "open")
    adjacent = BuildingAccessWindow(
        building=building,
        schedule_type="term",
        day_type="weekday",
        start_time=time(19, 30),
        end_time=time(22),
        access_level="id_required",
    )
    adjacent.full_clean()
    overlapping = BuildingAccessWindow(
        building=building,
        schedule_type="term",
        day_type="weekday",
        start_time=time(19),
        end_time=time(20),
        access_level="id_required",
    )
    with pytest.raises(ValidationError):
        overlapping.full_clean()
    # A different schedule type or day type is not an overlap.
    other = BuildingAccessWindow(
        building=building,
        schedule_type="break",
        day_type="weekday",
        start_time=time(19),
        end_time=time(20),
        access_level="open",
    )
    other.full_clean()


@pytest.mark.django_db
def test_end_before_start_fails_full_clean_and_the_database():
    building = make_building()
    bad = BuildingAccessWindow(
        building=building,
        schedule_type="term",
        day_type="monday",
        start_time=time(17),
        end_time=time(9),
        access_level="open",
    )
    with pytest.raises(ValidationError):
        bad.full_clean()
    with pytest.raises(IntegrityError), transaction.atomic():
        BuildingAccessWindow.objects.bulk_create([bad])


@pytest.mark.django_db
def test_duplicate_window_start_raises_integrity_error():
    building = make_building()
    add_window(building, "term", "weekday", time(7), time(9), "open")
    with pytest.raises(IntegrityError), transaction.atomic():
        add_window(building, "term", "weekday", time(7), time(10), "open")


@pytest.mark.django_db
def test_calendar_period_end_before_start_fails_full_clean_and_the_database():
    period = CalendarPeriod(
        name="Backwards", kind="break", start_date=date(2026, 11, 5), end_date=date(2026, 11, 1)
    )
    with pytest.raises(ValidationError):
        period.full_clean()
    with pytest.raises(IntegrityError), transaction.atomic():
        CalendarPeriod.objects.bulk_create([period])


@pytest.mark.django_db
def test_building_access_fields_default_to_unknown():
    building = make_building()
    assert building.access_schedule_status == "unknown"
    assert building.access_source_url == ""
    assert building.access_retrieved_on is None


@pytest.mark.django_db
def test_admin_inline_and_period_admin_render(admin_client):
    building = make_building()
    add_window(building, "term", "weekday", time(7), time(9), "open")
    response = admin_client.get(reverse("admin:resources_building_change", args=[building.pk]))
    assert response.status_code == 200
    assert "access_windows" in response.content.decode()
    assert admin_client.get(reverse("admin:resources_calendarperiod_changelist")).status_code == 200

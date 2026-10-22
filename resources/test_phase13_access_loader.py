"""Phase 13 task 1 (Group C): resources/access_loader.py loads the access page's windows and
the Registrar's calendar periods, create-if-absent, and reports what it could not load."""

from datetime import date, datetime, time
from decimal import Decimal
from io import StringIO
from zoneinfo import ZoneInfo

import pytest
from django.core.management import call_command

from resources.access import access_now
from resources.access_loader import load_access_schedule
from resources.access_schedule_data import (
    ACCESS_SCHEDULES,
    CALENDAR_PERIODS,
    SOURCE_RETRIEVED,
    SOURCE_URL,
    win,
)
from resources.models import Building, BuildingAccessWindow, CalendarPeriod, Resource

pytestmark = pytest.mark.django_db

RETRIEVED = date.fromisoformat(SOURCE_RETRIEVED)
NEW_YORK = ZoneInfo("America/New_York")


def make_building(name, **extra):
    return Building.objects.create(
        name=name,
        campus_number=extra.pop("campus_number", name[:4]),
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
        building_type="academic",
        **extra,
    )


@pytest.fixture
def seeded_buildings():
    """Every building the data names by seed name, as the demo seed creates them."""
    return {
        row["seed_name"]: make_building(row["seed_name"])
        for row in ACCESS_SCHEDULES
        if row["seed_name"]
    }


def load(schedules=ACCESS_SCHEDULES, periods=CALENDAR_PERIODS, stdout=None):
    return load_access_schedule(
        schedules=schedules,
        periods=periods,
        source_url=SOURCE_URL,
        retrieved_on=RETRIEVED,
        stdout=stdout,
    )


def one_row(**overrides):
    row = {
        "page_name": "Test Hall",
        "seed_name": "Test Hall",
        "term": [win([0, 1, 2, 3, 4], "07:00", "19:30", "open")],
        "break": [win([0, 1, 2, 3, 4], "07:00", "18:00", "id_required")],
    }
    row.update(overrides)
    return [row]


def at(year, month, day, hour=12, minute=0):
    return datetime(year, month, day, hour, minute, tzinfo=NEW_YORK)


def counts():
    return (BuildingAccessWindow.objects.count(), CalendarPeriod.objects.count())


# --- the real data -------------------------------------------------------------------


def test_the_real_data_loads_onto_a_seeded_database(seeded_buildings):
    summary = load()
    windows = BuildingAccessWindow.objects.count()
    assert windows > 100
    assert CalendarPeriod.objects.count() == len(CALENDAR_PERIODS)
    on_page = [row for row in ACCESS_SCHEDULES if row["seed_name"]]
    assert Building.objects.filter(access_windows__isnull=False).distinct().count() == len(on_page)
    assert f"{windows} windows created" in summary
    assert f"{len(on_page)} buildings matched" in summary


def test_a_second_run_creates_nothing(seeded_buildings):
    load()
    before = counts()
    summary = load()
    assert counts() == before
    assert "0 windows created" in summary and "0 periods created" in summary
    assert "already there" in summary


def test_an_admin_edited_window_survives_a_rerun(seeded_buildings):
    load()
    barnard = seeded_buildings["Barnard"]
    window = barnard.access_windows.filter(schedule_type="term").first()
    window.end_time = time(21, 0)
    window.note = "Admin: extended for finals"
    window.save()
    other = barnard.access_windows.filter(schedule_type="term").exclude(pk=window.pk).first()
    other.delete()  # an admin may remove one too
    kept = counts()
    load()
    assert counts() == kept
    window.refresh_from_db()
    assert window.end_time == time(21, 0) and window.note == "Admin: extended for finals"
    assert not BuildingAccessWindow.objects.filter(pk=other.pk).exists()


def test_an_admin_edited_calendar_period_is_not_modified(seeded_buildings):
    load()
    period = CalendarPeriod.objects.get(name="Labor Day")
    period.source = "Admin: confirmed with facilities"
    period.unconfirmed = True
    period.save()
    load()
    period.refresh_from_db()
    assert period.source == "Admin: confirmed with facilities" and period.unconfirmed is True
    assert CalendarPeriod.objects.filter(name="Labor Day").count() == 1


def test_each_schedule_type_is_loaded_on_its_own():
    building = make_building("Test Hall")
    load(one_row(), periods=[])
    building.access_windows.filter(schedule_type="break").delete()
    load(one_row(), periods=[])
    # break has none left, so it is loaded; term already had windows, so it is left alone
    assert building.access_windows.filter(schedule_type="term").count() == 1
    assert building.access_windows.filter(schedule_type="break").count() == 1


# --- matching ----------------------------------------------------------------------------


def test_rows_for_buildings_that_are_not_in_the_database_are_listed_not_created(
    seeded_buildings,
):
    out = StringIO()
    buildings_before, resources_before = Building.objects.count(), Resource.objects.count()
    summary = load(stdout=out)
    unmatched = [row["page_name"] for row in ACCESS_SCHEDULES if not row["seed_name"]]
    assert unmatched, "the data has rows for buildings the seed does not have"
    for name in unmatched:
        assert f"unmatched, not created: {name}" in out.getvalue()
        assert name in summary
    assert f"{len(unmatched)} skipped" in summary
    assert (Building.objects.count(), Resource.objects.count()) == (
        buildings_before,
        resources_before,
    )


def test_matching_ignores_case_and_uses_the_page_name_and_aliases():
    make_building("TEST hall")
    make_building("Housing & Residence Life")
    rows = one_row(seed_name="Test Hall") + one_row(
        page_name="Housing and Residence Life", seed_name="not the seed spelling"
    )
    summary = load(rows, periods=[])
    assert "2 buildings matched" in summary
    assert BuildingAccessWindow.objects.filter(building__name="TEST hall").exists()
    assert BuildingAccessWindow.objects.filter(building__name="Housing & Residence Life").exists()


def test_a_near_miss_is_never_matched_by_guesswork():
    make_building("Atkins Library")
    out = StringIO()
    summary = load(one_row(page_name="Atkins", seed_name="Atkins"), periods=[], stdout=out)
    assert BuildingAccessWindow.objects.count() == 0
    assert "unmatched, not created: Atkins" in out.getvalue() and "1 skipped" in summary


def test_two_buildings_with_the_same_name_are_reported_not_picked():
    make_building("Test Hall", campus_number="0001")
    make_building("test hall", campus_number="0002")
    out = StringIO()
    load(one_row(), periods=[], stdout=out)
    assert BuildingAccessWindow.objects.count() == 0
    assert "2 buildings are named" in out.getvalue()


# --- status and source ------------------------------------------------------------------


def test_matched_buildings_get_status_source_and_retrieval_date(seeded_buildings):
    load()
    barnard = Building.objects.get(name="Barnard")
    assert barnard.access_schedule_status == Building.AccessScheduleStatus.PUBLISHED
    assert barnard.access_source_url == SOURCE_URL
    assert barnard.access_retrieved_on == RETRIEVED
    assert isinstance(barnard.access_retrieved_on, date)


def test_a_row_can_mark_its_building_own_page_with_its_own_url():
    building = make_building("Test Hall")
    load(
        one_row(schedule_status="own_page", source_url="https://example.edu/hall"),
        periods=[],
    )
    building.refresh_from_db()
    assert building.access_schedule_status == "own_page"
    assert building.access_source_url == "https://example.edu/hall"


def test_a_status_an_admin_already_set_is_not_overwritten():
    building = make_building(
        "Test Hall",
        access_schedule_status=Building.AccessScheduleStatus.NOT_PUBLISHED,
        access_source_url="https://example.edu/admin-set",
    )
    load(one_row(), periods=[])
    building.refresh_from_db()
    assert building.access_schedule_status == "not_published"
    assert building.access_source_url == "https://example.edu/admin-set"
    assert building.access_retrieved_on is None
    assert building.access_windows.exists()  # the windows still loaded


def test_buildings_off_the_access_page_stay_unknown(seeded_buildings):
    atkins = make_building("Atkins")
    load()
    atkins.refresh_from_db()
    assert atkins.access_schedule_status == Building.AccessScheduleStatus.UNKNOWN
    assert not atkins.access_windows.exists()


# --- validation ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad_window,reason",
    [
        (win([7], "07:00", "19:00", "open"), "weekday numbers"),
        (win([-1], "07:00", "19:00", "open"), "weekday numbers"),
        (win([], "07:00", "19:00", "open"), "no days"),
        (win([0], "7am", "19:00", "open"), "not an HH:MM"),
        (win([0], "07:00", "25:00", "open"), "not an HH:MM"),
        (win([0], "19:00", "07:00", "open"), "opens at 19:00 but closes at 07:00"),
        (win([0], "07:00", "07:00", "open"), "opens at 07:00 but closes at 07:00"),
        (win([0], "07:00", "19:00", "restricted"), "not open or id_required"),
        (win([0], "07:00", "19:00", "open", "x" * 201), "longer than 200"),
    ],
)
def test_an_invalid_row_is_skipped_and_reported_without_stopping_the_load(bad_window, reason):
    make_building("Test Hall")
    make_building("Good Hall")
    rows = one_row(term=[bad_window]) + one_row(page_name="Good Hall", seed_name="Good Hall")
    out = StringIO()
    summary = load(rows, periods=[], stdout=out)
    assert reason in out.getvalue()
    assert "Test Hall term" in summary and "invalid rows skipped" in summary
    assert not BuildingAccessWindow.objects.filter(
        building__name="Test Hall", schedule_type="term"
    ).exists()
    # the rest of that row and the next row still loaded
    assert BuildingAccessWindow.objects.filter(
        building__name="Test Hall", schedule_type="break"
    ).exists()
    assert BuildingAccessWindow.objects.filter(building__name="Good Hall").count() == 2


def test_overlapping_windows_on_one_day_are_rejected_like_the_admin_does():
    make_building("Test Hall")
    overlapping = [win([0, 1], "07:00", "12:00", "open"), win([1], "11:00", "13:00", "id_required")]
    out = StringIO()
    load(one_row(term=overlapping), periods=[], stdout=out)
    assert "overlap" in out.getvalue()
    assert not BuildingAccessWindow.objects.filter(schedule_type="term").exists()


def test_back_to_back_windows_are_fine():
    make_building("Test Hall")
    load(one_row(), periods=[])
    building_windows = [
        win([0], "07:00", "12:00", "open"),
        win([0], "12:00", "13:00", "id_required"),
    ]
    Building.objects.all().delete()
    make_building("Test Hall")
    load(one_row(term=building_windows), periods=[])
    assert BuildingAccessWindow.objects.filter(schedule_type="term").count() == 2


def test_an_unknown_schedule_status_skips_the_row():
    make_building("Test Hall")
    out = StringIO()
    load(one_row(schedule_status="maybe"), periods=[], stdout=out)
    assert "schedule_status" in out.getvalue()
    assert not BuildingAccessWindow.objects.exists()


@pytest.mark.parametrize(
    "bad,reason",
    [
        ({"kind": "party"}, "not holiday or break"),
        ({"start": "2026-13-01"}, "YYYY-MM-DD"),
        ({"start": "2026-09-08", "end": "2026-09-07"}, "ends before it starts"),
        ({"name": ""}, "needs a name"),
    ],
)
def test_an_invalid_calendar_period_is_skipped_and_reported(bad, reason):
    good = dict(CALENDAR_PERIODS[0])
    broken = {**CALENDAR_PERIODS[1], **bad}
    out = StringIO()
    summary = load([], periods=[broken, good], stdout=out)
    assert reason in out.getvalue()
    assert CalendarPeriod.objects.count() == 1 and "invalid rows skipped" in summary


def test_the_whole_load_is_one_transaction(monkeypatch):
    make_building("Test Hall")
    make_building("Good Hall")
    calls = []
    real = CalendarPeriod.objects.get_or_create

    def explode(*args, **kwargs):
        calls.append(1)
        raise RuntimeError("database went away")

    monkeypatch.setattr(CalendarPeriod.objects, "get_or_create", explode)
    with pytest.raises(RuntimeError):
        load(one_row() + one_row(page_name="Good Hall", seed_name="Good Hall"))
    assert calls and BuildingAccessWindow.objects.count() == 0  # windows rolled back too
    monkeypatch.setattr(CalendarPeriod.objects, "get_or_create", real)


# --- what access.py reads ----------------------------------------------------------------


def test_weekday_and_weekend_groups_become_single_rows():
    building = make_building("Test Hall")
    rows = one_row(
        term=[
            win([0, 1, 2, 3, 4], "07:00", "19:30", "open"),
            win([5, 6], "07:00", "18:00", "id_required"),
            win(range(7), "00:00", "01:00", "open"),
        ]
    )
    load(rows, periods=[])
    types = sorted(
        building.access_windows.filter(schedule_type="term").values_list("day_type", flat=True)
    )
    assert types == ["weekday", "weekday", "weekend", "weekend"]


def test_a_schedule_with_a_one_day_row_uses_one_row_per_day_throughout():
    """Price Counseling and Waddell: a specific day outranks the group in access.py, so mixing
    would hide the group's windows on that day."""
    building = make_building("Test Hall")
    load(
        one_row(
            term=[
                win([0, 1, 2, 4], "08:00", "17:00", "open"),
                win([3], "09:00", "17:00", "open"),
            ]
        ),
        periods=[],
    )
    term = building.access_windows.filter(schedule_type="term")
    assert sorted(term.values_list("day_type", flat=True)) == [
        "friday",
        "monday",
        "thursday",
        "tuesday",
        "wednesday",
    ]
    assert term.get(day_type="thursday").start_time == time(9, 0)
    assert term.get(day_type="monday").start_time == time(8, 0)


def test_access_now_reads_what_was_loaded(seeded_buildings):
    load()
    barnard = Building.objects.get(name="Barnard")
    assert access_now(barnard, at(2026, 10, 20, 12)).level == "open"  # Tuesday, term
    evening = access_now(barnard, at(2026, 10, 20, 20))
    assert evening.level == "id_required" and evening.basis == "term"
    assert access_now(barnard, at(2026, 10, 20, 23)).level == "restricted"
    assert access_now(barnard, at(2026, 10, 24, 12)).level == "restricted"  # Saturday, no window


def test_a_holiday_overrides_the_term_schedule(seeded_buildings):
    load()
    barnard = Building.objects.get(name="Barnard")
    labor_day = access_now(barnard, at(2026, 9, 7, 12))  # a Monday that is a holiday
    assert labor_day.level == "restricted" and labor_day.basis == "holiday"
    assert access_now(barnard, at(2026, 9, 8, 12)).level == "open"  # the next day is term


def test_the_loaded_break_windows_apply_in_a_break_and_a_holiday_beats_the_break(
    seeded_buildings, monkeypatch
):
    from resources import access

    load()
    barnard = Building.objects.get(name="Barnard")
    # The registrar's no-classes days are unconfirmed, so they only count as a break when the
    # project switch says so; Thanksgiving (Nov 25-28) also has University Closed on the 26th-27th.
    monkeypatch.setattr(access, "APPLY_UNCONFIRMED_PERIODS", True)
    wednesday = access_now(barnard, at(2026, 11, 25, 12))
    assert wednesday.basis == "break" and wednesday.level == "id_required"
    closed = access_now(barnard, at(2026, 11, 26, 12))
    assert closed.level == "restricted" and closed.basis == "holiday"
    monkeypatch.setattr(access, "APPLY_UNCONFIRMED_PERIODS", False)
    assert access_now(barnard, at(2026, 11, 25, 12)).basis == "term"


def test_unconfirmed_breaks_load_flagged_unconfirmed(seeded_buildings):
    load()
    recess = CalendarPeriod.objects.get(name="Student Recess (fall break)")
    assert recess.unconfirmed is True and recess.kind == "break"
    assert CalendarPeriod.objects.get(name="Labor Day").unconfirmed is False


def test_a_building_with_no_listed_window_is_restricted_there(seeded_buildings):
    """Only open and id_required are listed, so every other hour is restricted."""
    load()
    waddell = Building.objects.get(name="Waddell Center for Student Health & Wellbeing")
    assert access_now(waddell, at(2026, 10, 20, 3)).level == "restricted"
    sunday = access_now(waddell, at(2026, 10, 25, 12))
    assert sunday.level == "restricted" and sunday.basis == "term"


def test_waddell_opens_an_hour_later_on_thursday(seeded_buildings):
    load()
    waddell = Building.objects.get(name="Waddell Center for Student Health & Wellbeing")
    assert access_now(waddell, at(2026, 10, 21, 8, 30)).level == "open"  # Wednesday
    assert access_now(waddell, at(2026, 10, 22, 8, 30)).level == "restricted"  # Thursday
    assert access_now(waddell, at(2026, 10, 22, 9, 30)).level == "open"


# --- the seed step ------------------------------------------------------------------------


def test_the_seed_now_loads_the_schedule_and_prints_counts_not_a_skip():
    out = StringIO()
    call_command("seed_demo", "--full", verbosity=0, stdout=out)
    text = out.getvalue()
    assert "loader not built yet" not in text
    assert "access schedule:" in text
    assert BuildingAccessWindow.objects.exists() and CalendarPeriod.objects.exists()
    before = counts()
    second = StringIO()
    call_command("seed_demo", "--full", verbosity=0, stdout=second)
    assert counts() == before
    assert "0 windows created" in second.getvalue()


def test_a_building_whose_every_window_was_invalid_is_not_marked_published():
    building = make_building("Test Hall")
    bad = [win([0], "19:00", "07:00", "open")]
    load(one_row(term=bad, **{"break": bad}), periods=[])
    building.refresh_from_db()
    assert building.access_schedule_status == Building.AccessScheduleStatus.UNKNOWN
    assert building.access_source_url == "" and building.access_retrieved_on is None


@pytest.mark.parametrize(
    "page_name,building_name",
    [
        ("Bioinformatics Building", "Bioinformatics"),
        ("Honeywell Innovation Hub (formerly Burson Building)", "Honeywell Innovation Hub"),
        ("Housing and Residence Life", "Housing & Residence Life"),
        ("King Building", "King"),
        ("Reese Building", "Reese"),
        ("Rowe Arts Building", "Rowe"),
    ],
)
def test_every_alias_matches_its_building_when_the_seed_name_does_not(page_name, building_name):
    make_building(building_name)
    load(
        one_row(page_name=page_name, seed_name="a seed name that matches nothing"),
        periods=[],
    )
    assert BuildingAccessWindow.objects.filter(building__name=building_name).exists()

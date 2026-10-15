"""Group A, Phase 13 tasks 2-4 (docs/pipeline/group-a/09-phase11-13-group-a-plan.md):
building access windows, calendar periods, access_now and Near Me wiring.
Its own file so it does not conflict with tests.py."""

import itertools
from datetime import date, datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.urls import reverse

from resources import access
from resources.access import access_now, access_snapshot, access_status_payload
from resources.models import Building, BuildingAccessWindow, CalendarPeriod, Category, Resource
from resources.ranking import CLOSED_PENALTY, rank_resources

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


# --- T14 access_now ------------------------------------------------------------


def at(month, day, hour=12, minute=0, second=0):
    """A 2026 instant in America/New_York."""
    return datetime(2026, month, day, hour, minute, second, tzinfo=EASTERN)


@pytest.fixture
def periods(db):
    return [
        CalendarPeriod.objects.create(
            name="Labor Day", kind="holiday", start_date=date(2026, 9, 7), end_date=date(2026, 9, 7)
        ),
        CalendarPeriod.objects.create(
            name="Student Recess",
            kind="break",
            start_date=date(2026, 10, 12),
            end_date=date(2026, 10, 13),
            unconfirmed=True,
        ),
        CalendarPeriod.objects.create(
            name="Thanksgiving no classes",
            kind="break",
            start_date=date(2026, 11, 25),
            end_date=date(2026, 11, 28),
        ),
        CalendarPeriod.objects.create(
            name="Thanksgiving closed",
            kind="holiday",
            start_date=date(2026, 11, 26),
            end_date=date(2026, 11, 27),
        ),
    ]


@pytest.fixture
def term_building(periods):
    """Weekday open 07:00-19:30 then 49er ID until 22:00; break weekday ID 07:00-18:00."""
    building = make_building()
    add_window(building, "term", "weekday", time(7), time(19, 30), "open")
    add_window(building, "term", "weekday", time(19, 30), time(22), "id_required")
    add_window(building, "break", "weekday", time(7), time(18), "id_required")
    return building


def test_term_weekday_noon_is_open_with_term_basis(term_building):
    status = access_now(term_building, at(10, 20, 12))
    assert (status.level, status.basis, status.changes_soon) == ("open", "term", False)


def test_term_evening_is_id_required_not_restricted(term_building):
    assert access_now(term_building, at(10, 20, 20)).level == "id_required"


def test_upper_bound_is_exclusive(term_building):
    assert access_now(term_building, at(10, 20, 22)).level == "restricted"
    assert access_now(term_building, at(10, 20, 21, 59)).level == "id_required"
    assert access_now(term_building, at(10, 20, 19, 29)).level == "open"
    assert access_now(term_building, at(10, 20, 19, 30)).level == "id_required"


def test_changes_soon_window_is_thirty_minutes_inclusive(term_building):
    near = access_now(term_building, at(10, 20, 19, 10))
    assert near.changes_soon is True
    assert near.next_level == "id_required"
    assert near.next_change_at == at(10, 20, 19, 30)
    assert access_now(term_building, at(10, 20, 18, 59)).changes_soon is False
    assert access_now(term_building, at(10, 20, 19, 0)).changes_soon is True


def test_utc_input_is_evaluated_in_campus_time(term_building):
    utc_instant = datetime(2026, 10, 20, 23, 30, tzinfo=ZoneInfo("UTC"))
    assert access_now(term_building, utc_instant).level == "id_required"


def test_naive_datetime_raises(term_building):
    with pytest.raises(ValueError):
        access_now(term_building, datetime(2026, 10, 20, 12, 0))


def test_saturday_without_weekend_window_is_restricted(term_building):
    assert access_now(term_building, at(10, 17, 12)).level == "restricted"


def test_break_uses_break_windows_and_names_the_period(term_building):
    wed = access_now(term_building, at(11, 25, 12))
    assert (wed.level, wed.basis, wed.period_name) == (
        "id_required",
        "break",
        "Thanksgiving no classes",
    )
    assert access_now(term_building, at(11, 28, 12)).level == "restricted"


def test_holiday_beats_break(term_building):
    status = access_now(term_building, at(11, 26, 12))
    assert (status.level, status.basis) == ("restricted", "holiday")
    assert status.period_name == "Thanksgiving closed"


def test_holiday_restricts_every_building_including_typical_hours_only(term_building):
    typical_only = make_building(typical_open_time=time(8), typical_close_time=time(17))
    for building in (term_building, typical_only):
        status = access_now(building, at(9, 7, 12))
        assert (status.level, status.basis) == ("restricted", "holiday")


def test_unconfirmed_break_applies_and_is_flagged(term_building, monkeypatch):
    applied = access_now(term_building, at(10, 13, 12))
    assert (applied.level, applied.basis, applied.unconfirmed) == ("id_required", "break", True)
    monkeypatch.setattr(access, "APPLY_UNCONFIRMED_PERIODS", False)
    ignored = access_now(term_building, at(10, 13, 12))
    assert (ignored.level, ignored.basis, ignored.unconfirmed) == ("open", "term", False)


def test_break_without_break_windows_falls_back_to_term(periods):
    building = make_building()
    add_window(building, "term", "weekday", time(7), time(19, 30), "open")
    status = access_now(building, at(11, 25, 12))
    assert (status.level, status.basis, status.unconfirmed) == ("open", "term", False)


def test_specific_day_outranks_weekday(periods):
    building = make_building()
    add_window(building, "term", "weekday", time(9), time(17), "open")
    add_window(building, "term", "friday", time(9), time(16), "open")
    assert access_now(building, at(10, 22, 16, 30)).level == "open"  # Thursday
    assert access_now(building, at(10, 23, 16, 30)).level == "restricted"  # Friday


def test_admin_edit_takes_effect_on_the_next_call(term_building):
    assert access_now(term_building, at(10, 20, 12)).level == "open"
    CalendarPeriod.objects.create(
        name="Surprise closure",
        kind="holiday",
        start_date=date(2026, 10, 20),
        end_date=date(2026, 10, 20),
    )
    assert access_now(term_building, at(10, 20, 12)).level == "restricted"


def test_typical_hours_fallback_when_there_are_no_windows(periods):
    day = make_building(typical_open_time=time(8), typical_close_time=time(17))
    noon = access_now(day, at(10, 20, 12))
    assert (noon.level, noon.basis) == ("open", "typical_hours")
    assert access_now(day, at(10, 20, 18)).level == "restricted"
    night = make_building(typical_open_time=time(22), typical_close_time=time(2))
    assert access_now(night, at(10, 20, 23)).level == "open"
    assert access_now(night, at(10, 20, 1)).level == "open"
    assert access_now(night, at(10, 20, 12)).level == "restricted"


def test_unknown_building_is_none_never_restricted(periods):
    unknown = make_building()
    status = access_now(unknown, at(10, 20, 12))
    assert (status.level, status.basis, status.changes_soon) == (None, "unknown", False)
    assert status.next_change_at is None


def test_next_change_looks_across_days_and_into_a_holiday(term_building):
    # Tuesday 22:30 is restricted; the next change is Wednesday 07:00 opening.
    status = access_now(term_building, at(10, 20, 22, 30))
    assert status.next_change_at == at(10, 21, 7)
    assert status.next_level == "open"
    assert status.changes_soon is False
    # Day before Labor Day (Sunday 6 Sep): restricted, and Monday's holiday does
    # not make a different level, so there is no change in the week.
    sunday = access_now(term_building, at(9, 6, 12))
    assert sunday.level == "restricted"


def test_today_windows_and_payload_shape(term_building):
    status = access_now(term_building, at(10, 20, 12))
    assert [(w.start, w.end, w.level) for w in status.today_windows] == [
        (time(7), time(19, 30), "open"),
        (time(19, 30), time(22), "id_required"),
    ]
    payload = access_status_payload(status)
    assert set(payload) == {
        "level",
        "changes_soon",
        "next_change_at",
        "next_level",
        "basis",
        "unconfirmed",
        "period_name",
        "note",
        "today_windows",
    }
    assert payload["today_windows"][0] == {
        "start": "07:00",
        "end": "19:30",
        "level": "open",
        "note": "",
    }
    assert payload["next_change_at"] == at(10, 20, 19, 30).isoformat()


def test_window_note_is_exposed(periods):
    building = make_building()
    add_window(building, "term", "weekday", time(9), time(17), "open", note="closed noon to 1pm")
    assert access_now(building, at(10, 20, 12)).note == "closed noon to 1pm"


def test_snapshot_query_budget_and_guards(term_building, django_assert_num_queries):
    other = make_building()
    with django_assert_num_queries(2):
        snapshot = access_snapshot(at(10, 20, 12), [term_building.pk])
    with django_assert_num_queries(0):
        access_now(term_building, at(10, 20, 13), snapshot=snapshot)
    with django_assert_num_queries(2):
        access_now(term_building, at(10, 20, 12))
    with pytest.raises(ValueError):
        access_now(other, at(10, 20, 12), snapshot=snapshot)
    with pytest.raises(ValueError):
        access_now(term_building, at(10, 22, 12), snapshot=snapshot)


def test_inside_typical_hours_helper():
    assert access.inside_typical_hours(time(8), time(17), time(8))
    assert not access.inside_typical_hours(time(8), time(17), time(17))
    assert access.inside_typical_hours(time(0), time(0), time(15))
    assert access.inside_typical_hours(time(22), time(2), time(1))
    assert not access.inside_typical_hours(time(22), time(2), time(12))


# --- T15 ranking ---------------------------------------------------------------

ORIGIN = (Decimal("35.305808"), Decimal("-80.732184"))


def make_resource(building, name="Quiet Room", **overrides):
    category, _ = Category.objects.get_or_create(name="Study", defaults={"rank_tier": 3})
    fields = {"name": name, "building": building, "latitude": ORIGIN[0], "longitude": ORIGIN[1]}
    fields.update(overrides)
    resource = Resource.objects.create(**fields)
    resource.categories.add(category)
    return resource


def score_of(resource, when):
    ranked = rank_resources(*ORIGIN, resources=Resource.objects.filter(pk=resource.pk), now=when)
    return ranked[0]


def test_restricted_building_applies_exactly_the_closed_penalty(term_building):
    resource = make_resource(term_building)
    evening = score_of(resource, at(10, 20, 20))
    late = score_of(resource, at(10, 20, 22, 30))
    noon = score_of(resource, at(10, 20, 12))
    assert evening.score == noon.score  # id_required never penalises
    assert evening.access_level == "id_required" and not evening.is_closed
    assert late.access_level == "restricted" and late.is_closed
    assert evening.score - late.score == pytest.approx(CLOSED_PENALTY)


def test_unknown_building_applies_no_penalty(periods):
    resource = make_resource(make_building())
    ranked = score_of(resource, at(10, 20, 12))
    assert ranked.access_level is None and not ranked.is_closed


def test_resource_own_closed_hours_still_penalise_inside_an_open_building(term_building):
    resource = make_resource(term_building, typical_open_time=time(8), typical_close_time=time(9))
    ranked = score_of(resource, at(10, 20, 12))
    assert ranked.access_level == "open"
    assert ranked.is_closed


def test_standalone_resource_uses_only_its_own_hours(periods):
    bench = make_resource(None, name="Bench", typical_open_time=time(8), typical_close_time=time(9))
    ranked = score_of(bench, at(10, 20, 12))
    assert ranked.access_level is None and ranked.is_closed
    on_holiday = score_of(bench, at(9, 7, 8, 30))
    assert not on_holiday.is_closed  # holidays only restrict buildings


def test_ranking_queries_do_not_grow_with_the_building_count(
    periods, django_assert_max_num_queries
):
    for index in range(54):
        building = make_building(typical_open_time=time(8), typical_close_time=time(17))
        add_window(building, "term", "weekday", time(7), time(19), "open")
        make_resource(building, name=f"Resource {index}")
        make_resource(building, name=f"Second {index}")
    with django_assert_max_num_queries(5):
        ranked = rank_resources(*ORIGIN, now=at(10, 20, 12))
    assert len(ranked) == 108


def test_near_me_rows_carry_access_keys_and_keep_is_closed(term_building, client):
    make_resource(term_building)
    response = client.get(reverse("near_me"), {"lat": "35.3058", "lng": "-80.7321"})
    row = response.json()["results"][0]
    assert "is_closed" in row
    assert "access_level" in row and "access_changes_soon" in row


def test_map_payload_building_entries_carry_access_and_as_of(term_building):
    from resources.views import map_payload

    payload = map_payload()
    assert payload["access_as_of"]
    entry = next(b for b in payload["buildings"] if b["id"] == term_building.id)
    assert set(entry["access"]) == {
        "level",
        "changes_soon",
        "next_change_at",
        "next_level",
        "basis",
        "unconfirmed",
        "period_name",
        "note",
        "today_windows",
    }
    assert entry["hours"] == term_building.hours  # free-text hours untouched


def test_map_payload_access_queries_do_not_grow_with_buildings(
    periods, django_assert_max_num_queries
):
    from resources.views import map_payload

    for _ in range(3):
        add_window(make_building(), "term", "weekday", time(7), time(19), "open")
    with django_assert_max_num_queries(12) as small:
        map_payload()
    for _ in range(40):
        add_window(make_building(), "term", "weekday", time(7), time(19), "open")
    with django_assert_max_num_queries(len(small.captured_queries)):
        map_payload()


# --- Tester round 1: DST and lookahead boundary --------------------------------


def test_fall_back_hour_gap_is_measured_in_real_minutes(periods):
    """2026-11-01 01:50 EDT to the 02:00 EST close is 70 real minutes, not 10."""
    building = make_building(typical_open_time=time(22), typical_close_time=time(2))
    status = access_now(building, datetime(2026, 11, 1, 1, 50, tzinfo=EASTERN))
    assert status.level == "open"
    assert status.next_change_at == datetime(2026, 11, 1, 2, 0, tzinfo=EASTERN)
    assert status.changes_soon is False


def test_fall_back_repeated_hour_second_pass_is_handled(periods):
    """01:50 EST (fold=1, the repeated hour) is 10 real minutes before 02:00."""
    building = make_building(typical_open_time=time(22), typical_close_time=time(2))
    second_pass = datetime(2026, 11, 1, 1, 50, fold=1, tzinfo=EASTERN)
    status = access_now(building, second_pass)
    assert status.level == "open"
    assert status.changes_soon is True


def test_spring_forward_gap_is_measured_in_real_minutes(periods):
    """2027-03-14 02:xx does not exist; 01:50 EST to a 03:00 EDT close is 10 real
    minutes (naive wall clock says 70)."""
    building = make_building()
    add_window(building, "term", "sunday", time(0), time(3), "open")
    near = access_now(building, datetime(2027, 3, 14, 1, 50, tzinfo=EASTERN))
    assert near.level == "open"
    assert near.changes_soon is True
    # A 02:30 close lands in the nonexistent hour; 01:50 EST is then 100 real
    # minutes before it would take effect, not 40.
    other = make_building()
    add_window(other, "term", "sunday", time(0), time(2, 30), "open")
    far = access_now(other, datetime(2027, 3, 14, 1, 50, tzinfo=EASTERN))
    assert far.changes_soon is False


def test_change_on_the_last_lookahead_day_is_reported(periods):
    """A change exactly ACCESS_LOOKAHEAD_DAYS ahead must be found (guards the
    range(ACCESS_LOOKAHEAD_DAYS + 1) boundary)."""
    building = make_building()
    add_window(building, "term", "monday", time(9), time(17), "open")
    # Monday 19 Oct 18:00 is closed; the next opening is Monday 26 Oct 09:00,
    # exactly seven days ahead.
    status = access_now(building, at(10, 19, 18))
    assert status.level == "restricted"
    assert status.next_change_at == at(10, 26, 9)
    assert status.next_level == "open"

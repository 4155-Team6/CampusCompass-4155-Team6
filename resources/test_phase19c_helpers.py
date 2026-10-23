"""Phase 19c: the read-only helpers behind the resource page (resources.resource_page).
Unit tests with no template or request: what each helper decides, on its own."""

from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.utils import timezone

from resources.models import Building, BuildingAccessWindow, Category, Event, Resource, Tip
from resources.resource_page import (
    EVENTS_THIS_WEEK_SHOWN,
    TABS,
    availability_banner,
    build_resource_page,
    clean_tab,
    door_access,
    events_this_week,
    status_pill,
    type_pill,
)

NY = ZoneInfo("America/New_York")
pytestmark = pytest.mark.django_db


def make_building(**fields):
    return Building.objects.create(
        name=fields.pop("name", "Hall"),
        campus_number="9",
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
        building_type="academic",
        **fields,
    )


def make_resource(**fields):
    return Resource.objects.create(
        name="Lounge", latitude=Decimal("35.3061"), longitude=Decimal("-80.7322"), **fields
    )


def unsaved_tip(tip_type, signal="", text="", minutes_ago=0):
    return Tip(
        tip_type=tip_type,
        availability_signal=signal,
        text=text,
        created_at=timezone.now() - timedelta(minutes=minutes_ago),
    )


def test_clean_tab_never_raises():
    assert clean_tab(None) == "overview" and clean_tab("events") == "events"
    assert clean_tab("x" * 10_000) == "overview"


def test_door_access_from_published_windows_has_times_but_the_typical_fallback_has_none():
    now = datetime(2026, 10, 21, 10, 0, tzinfo=NY)  # a Wednesday
    published = make_building()
    for start, end, level in (
        (time(7), time(19, 30), "open"),
        (time(19, 30), time(22), "id_required"),
    ):
        BuildingAccessWindow.objects.create(
            building=published,
            schedule_type="term",
            day_type="weekday",
            start_time=start,
            end_time=end,
            access_level=level,
        )
    access = door_access(make_resource(building=published), now)
    assert access["label"] == "Open to all"
    assert [(w["label"], w["start"], w["end"]) for w in access["windows"]] == [
        ("Open to all", time(7), time(19, 30)),
        ("49er ID required", time(19, 30), time(22)),
    ]
    assert access["next_change_at"].astimezone(NY).time() == time(19, 30)

    typical = make_building(typical_open_time=time(7, 17), typical_close_time=time(22, 43))
    fallback = door_access(make_resource(building=typical), now)
    assert fallback["label"] and fallback["windows"] == [] and fallback["next_change_at"] is None


def test_the_tab_names_are_the_four_the_plan_asks_for():
    assert TABS == ("overview", "hours", "events", "reports")
    assert all(clean_tab(name) == name for name in TABS)
    assert clean_tab(None) == clean_tab(7) == clean_tab(["hours"]) == "overview"


@pytest.mark.parametrize(
    "icon,tone",
    [("armchair", "rest"), ("tools-kitchen-2", "food"), ("books", "quiet"), ("plug", "mute")],
)
def test_the_type_pill_takes_its_tone_from_the_first_categorys_icon(icon, tone):
    resource = make_resource()
    resource.categories.add(Category.objects.create(name="Cat", icon_key=icon, rank_tier=1))
    assert type_pill(resource) == {"label": "Cat", "tone": tone, "icon": icon}


def test_a_resource_with_no_category_has_no_type_pill():
    assert type_pill(make_resource()) is None


def test_the_banner_is_the_first_availability_tip_in_the_newest_first_list():
    tips = [
        unsaved_tip("issue", text="Broken outlet"),
        unsaved_tip("availability", "moderate", "Some seats", 5),
        unsaved_tip("availability", "full", "Packed", 90),
    ]
    banner = availability_banner(tips)
    assert (banner["label"], banner["tone"], banner["text"]) == ("Moderate", "food", "Some seats")


@pytest.mark.parametrize(
    "signal,label,tone",
    [("empty", "Quiet", "rest"), ("moderate", "Moderate", "food"), ("full", "Busy", "warn")],
)
def test_the_banner_label_is_the_crowd_word_the_dot_uses(signal, label, tone):
    """Phase 20d: the banner says Quiet, Moderate or Busy (resources/crowd.py), like the crowd dot."""
    banner = availability_banner([unsaved_tip("availability", signal)])
    assert (banner["label"], banner["tone"]) == (label, tone)


def test_no_banner_without_an_availability_tip_with_a_signal():
    assert availability_banner([]) is None
    assert availability_banner([unsaved_tip("issue"), unsaved_tip("heads_up")]) is None
    assert availability_banner([unsaved_tip("availability", "")]) is None


def test_door_access_is_none_without_a_building_and_unknown_wording_comes_from_the_model():
    assert door_access(make_resource(), timezone.now()) is None
    unknown = door_access(make_resource(building=make_building()), timezone.now())
    assert unknown["label"] is None and unknown["schedule_status"] == "Unknown"
    assert status_pill(unknown) is None and status_pill(None) is None
    not_published = make_building(
        name="Other", access_schedule_status=Building.AccessScheduleStatus.NOT_PUBLISHED
    )
    shown = door_access(make_resource(building=not_published), timezone.now())
    assert shown["schedule_status"] == "Access schedule not published"


def test_the_status_pill_follows_the_access_level():
    building = make_building()
    for level, tone in (("open", "rest"), ("id_required", "food"), ("restricted", "warn")):
        BuildingAccessWindow.objects.all().delete()
        for day in ("weekday", "weekend"):
            BuildingAccessWindow.objects.create(
                building=building,
                schedule_type="term",
                day_type=day,
                start_time=time(0, 0),
                end_time=time(23, 59, 59),
                access_level=level,
            )
        pill = status_pill(door_access(make_resource(building=building), timezone.now()))
        assert (
            pill["tone"] == tone and pill["label"] == BuildingAccessWindow.AccessLevel(level).label
        )


def test_events_this_week_keeps_the_next_seven_days_and_a_short_list():
    now = timezone.now()
    events = [
        Event(title=f"E{i}", start_time=now + timedelta(days=d))
        for i, d in enumerate((0.2, 1, 2, 3, 8))
    ]
    kept = events_this_week(events, now)
    assert [e.title for e in kept] == ["E0", "E1", "E2"] and len(kept) == EVENTS_THIS_WEEK_SHOWN
    assert events_this_week(events[-1:], now) == []  # eight days out: not this week
    assert events_this_week([], now) == []


def test_build_resource_page_counts_every_active_tip_and_caps_the_count():
    resource = make_resource()
    tips = [unsaved_tip("issue") for _ in range(10)]
    page = build_resource_page(
        resource, tab="nonsense", active_tips=tips, upcoming_events=[], tip_cap=10
    )
    assert page["tab"] == "overview"
    assert (page["tip_total"], page["tip_total_capped"]) == (10, True)
    few = build_resource_page(
        resource, tab="events", active_tips=tips[:3], upcoming_events=[], tip_cap=10
    )
    assert (few["tab"], few["tip_total"], few["tip_total_capped"]) == ("events", 3, False)
    assert few["availability_banner"] is None and few["door_access"] is None

"""Phase 13 task 5 (Group B): building door access on map pins, the building
panel, resource popups, Near Me rows and the detail pages.

Group A's rules (``resources/access.py``, ``test_phase13_access.py``) are not
re-tested here. This file covers the wording helper
(``access_display.access_display``), the ``access_display`` key it adds to
``map_payload``'s building entries, the detail pages' "Access" block, and that
map.js draws that copy rather than working access out itself.

All instants are 2026, America/New_York. The "term building" matches Group A's
fixture: weekday open 07:00-19:30, then 49er ID until 22:00, no weekend
windows, and break weekday 49er ID 07:00-18:00.

In its own file (not appended to tests.py) so it merges without an
end-of-file conflict, like the other phase test files.
"""

import itertools
import re
from datetime import date, datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.urls import reverse
from django.utils import timezone

from resources.access import access_now
from resources.access_display import (
    NOT_PUBLISHED_LABEL,
    UNKNOWN_LABEL,
    access_display,
    format_change,
    format_clock,
)
from resources.models import Building, BuildingAccessWindow, CalendarPeriod, Resource
from resources.tests import _PLAIN_STATIC_STORAGE, _map_js_code, _map_payload_from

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
    return access_display(
        access_now(building, moment), at=moment, schedule_status=building.access_schedule_status
    )


@pytest.fixture
def frozen_now(monkeypatch):
    """Pin ``timezone.now`` (used by map_payload and the detail views)."""

    def freeze(moment):
        monkeypatch.setattr(timezone, "now", lambda: moment)

    return freeze


# ---------------------------------------------------------------------------
# access_display: the status line
# ---------------------------------------------------------------------------


def test_clock_format():
    assert format_clock(time(19, 30)) == "7:30pm"
    assert format_clock(time(22)) == "10pm"
    assert format_clock(time(7)) == "7am"
    assert format_clock(time(12)) == "12pm"
    assert format_clock(time(0)) == "midnight"
    assert format_clock(time(23, 59, 59)) == "midnight"


def test_change_format_is_relative_to_today_in_campus_time():
    now = at(10, 20, 22)
    assert format_change(at(10, 20, 23), now) == "11pm"
    assert format_change(at(10, 21, 7), now) == "7am tomorrow"
    assert format_change(at(10, 26, 7), now) == "7am Mon"


def test_open_building_reads_like_the_plan_example(term_building):
    shown = display(term_building, at(10, 20, 12))
    assert shown["level"] == "open"
    assert shown["label"] == "Open to all"
    assert shown["text"] == "Open to all until 7:30pm, 49er ID until 10pm"
    assert shown["changes_soon"] is False
    assert shown["changes_soon_text"] == ""
    assert shown["context"] == ""


def test_8pm_weekday_reads_49er_id_required_not_closed(term_building):
    shown = display(term_building, at(10, 20, 20))
    assert shown["label"] == "49er ID required"
    assert shown["text"] == "49er ID required until 10pm"
    assert "closed" not in " ".join(str(v) for v in shown.values()).lower()


def test_changes_soon_label_names_the_next_level_and_time(term_building):
    shown = display(term_building, at(10, 20, 19, 10))
    assert shown["changes_soon"] is True
    assert shown["changes_soon_text"] == "Changes soon: 49er ID required from 7:30pm"
    late = display(term_building, at(10, 20, 21, 45))
    assert late["changes_soon_text"] == "Changes soon: restricted from 10pm"
    assert display(term_building, at(10, 20, 18, 59))["changes_soon"] is False


def test_restricted_says_when_it_opens(term_building):
    tonight = display(term_building, at(10, 20, 22, 30))
    assert tonight["label"] == "Restricted"
    assert tonight["text"] == "Restricted until 7am tomorrow, then open to all"
    friday_night = display(term_building, at(10, 23, 23))
    assert friday_night["text"] == "Restricted until 7am Mon, then open to all"


def test_break_schedule_applies_and_is_named(term_building):
    shown = display(term_building, at(11, 25, 12))
    assert shown["level"] == "id_required"
    assert shown["text"] == "49er ID required until 6pm"
    assert shown["context"] == "Thanksgiving no classes schedule."


def test_unconfirmed_break_is_labelled_as_assumed(term_building):
    shown = display(term_building, at(10, 13, 12))
    assert shown["level"] == "id_required"
    assert "Student Recess" in shown["context"]
    assert "does not confirm" in shown["context"]


def test_holiday_reads_restricted_for_every_building(term_building):
    typical_only = make_building(typical_open_time=time(8), typical_close_time=time(17))
    for building in (term_building, typical_only):
        shown = display(building, at(9, 7, 12))
        assert shown["label"] == "Restricted"
        assert shown["context"] == "Labor Day: every building is restricted."
    # On Thanksgiving the holiday beats the break, and the next opening is Monday.
    thanksgiving = display(term_building, at(11, 26, 12))
    assert thanksgiving["text"] == "Restricted until 7am Mon, then open to all"


def test_window_note_is_shown(periods):
    building = make_building()
    add_window(building, "term", "weekday", time(9), time(17), "open", note="closed noon to 1pm")
    shown = display(building, at(10, 20, 10))
    assert shown["text"] == "Open to all until 5pm"
    assert shown["note"] == "closed noon to 1pm"


def test_open_until_midnight_uses_the_real_next_change(periods):
    building = make_building()
    add_window(building, "term", "weekday", time(0), time(23, 59, 59), "open")
    shown = display(building, at(10, 23, 12))  # Friday: no weekend windows
    assert shown["text"] == "Open to all until midnight"
    tuesday = display(building, at(10, 20, 12))
    assert tuesday["text"] == "Open to all until midnight"


def test_typical_hours_fallback_shows_the_level_without_clock_times(periods):
    building = make_building(typical_open_time=time(7, 17), typical_close_time=time(22, 43))
    open_now = display(building, at(10, 20, 12))
    assert (open_now["level"], open_now["text"]) == ("open", "Open to all")
    assert "typical hours" in open_now["context"]
    soon = display(building, at(10, 20, 22, 20))
    assert soon["changes_soon_text"] == "Changes soon: restricted within 30 minutes"
    for shown in (open_now, soon, display(building, at(10, 20, 23))):
        words = " ".join(str(v) for v in shown.values())
        for fragment in ("7:17", "07:17", "22:43", "10:43"):
            assert fragment not in words


def test_unknown_access_is_never_restricted(periods):
    unknown = make_building()
    assert display(unknown, at(10, 20, 12))["label"] == UNKNOWN_LABEL
    not_published = make_building(access_schedule_status="not_published")
    shown = display(not_published, at(10, 20, 12))
    assert shown["level"] == "unknown"
    assert shown["label"] == shown["text"] == NOT_PUBLISHED_LABEL == "Access schedule not published"
    assert shown["changes_soon"] is False


# ---------------------------------------------------------------------------
# map_payload and the map page
# ---------------------------------------------------------------------------


@_PLAIN_STATIC_STORAGE
def test_map_payload_buildings_carry_access_display_from_the_same_status(
    term_building, client, frozen_now
):
    frozen_now(at(10, 20, 19, 10))
    payload = _map_payload_from(client.get(reverse("map")))
    entry = next(b for b in payload["buildings"] if b["id"] == term_building.id)
    assert entry["access"]["level"] == entry["access_display"]["level"] == "open"
    assert entry["access_display"]["text"] == "Open to all until 7:30pm, 49er ID until 10pm"
    assert entry["access_display"]["changes_soon_text"] == (
        "Changes soon: 49er ID required from 7:30pm"
    )
    assert payload["access_as_of"] == at(10, 20, 19, 10).isoformat()


def test_map_js_draws_access_from_the_payload_not_its_own_rules():
    code = _map_js_code()
    assert "access_display" in code
    # No client-side re-implementation of the access rules.
    for raw in ("today_windows", "next_change_at", "typical_open_time", "typical_close_time"):
        assert raw not in code
    # Pins: the level tag, the clock for changes soon, and the words in the title.
    assert "accessPinHtml(b)" in code
    assert "title: accessPinTitle(b)" in code
    assert '"Changes soon"' in code
    # Building panel, resource popups (the building's access) and Near Me.
    assert 'accessNodes(b, "Access", false)' in code
    assert 'r.building ? accessNodes(r.building, "Building access", true) : null' in code
    assert 'inputs.push(["Access", access])' in code
    # Labelled "Access", never "Hours".
    assert '"Hours' not in code


def test_map_js_keeps_phase8_parking_and_phase12_directions():
    code = _map_js_code()
    assert "parkingAvailabilityNodes(p)" in code
    assert "parkingGaugeHtml(p)" in code
    assert code.count("directionsLinks(") >= 5  # definition + building, resource, parking, Near Me


def test_access_cue_is_not_colour_alone():
    from pathlib import Path

    from django.conf import settings

    js = _map_js_code()
    for level in ("open", "id_required", "restricted", "unknown"):
        assert f'"access-{level}"' in js  # a distinct icon per level
    css = (Path(settings.BASE_DIR) / "static" / "css" / "site.css").read_text("utf-8")
    assert ".cc-access--open" in css and ".cc-access-soon" in css
    # Only existing theme tokens, so dark mode follows without new colours.
    block = css[css.index("/* Building door access (Phase 13 task 5)") :]
    assert not re.search(r"#[0-9a-fA-F]{3,6}\b", block)


# ---------------------------------------------------------------------------
# Detail pages
# ---------------------------------------------------------------------------


@_PLAIN_STATIC_STORAGE
def test_building_page_shows_access_with_source(term_building, client, frozen_now):
    frozen_now(at(10, 20, 20))
    content = client.get(reverse("building_detail", args=[term_building.pk])).content.decode()
    assert "<strong>Access:</strong>" in content
    assert "cc-access--id_required" in content
    assert "49er ID required until 10pm" in content
    assert "Door access, not service hours." in content
    assert term_building.access_source_url in content


@_PLAIN_STATIC_STORAGE
def test_building_page_changes_soon_pill(term_building, client, frozen_now):
    frozen_now(at(10, 20, 19, 10))
    content = client.get(reverse("building_detail", args=[term_building.pk])).content.decode()
    assert "Changes soon</span>" in re.sub(r"\s+", " ", content).replace(" </span>", "</span>")
    assert "Changes soon: 49er ID required from 7:30pm" in content


@_PLAIN_STATIC_STORAGE
def test_resource_page_inherits_its_buildings_access(term_building, client, frozen_now):
    frozen_now(at(10, 20, 22, 30))
    resource = Resource.objects.create(
        name="Access UI lounge",
        building=term_building,
        latitude=term_building.latitude,
        longitude=term_building.longitude,
    )
    content = client.get(reverse("resource_detail", args=[resource.pk])).content.decode()
    assert "<strong>Building access:</strong>" in content
    assert "Restricted until 7am tomorrow, then open to all" in content


@_PLAIN_STATIC_STORAGE
def test_standalone_resource_page_has_no_access_block(periods, client):
    resource = Resource.objects.create(
        name="Access UI bench", latitude=Decimal("35.3"), longitude=Decimal("-80.73")
    )
    content = client.get(reverse("resource_detail", args=[resource.pk])).content.decode()
    assert "cc-access-card" not in content


@_PLAIN_STATIC_STORAGE
def test_typical_only_building_page_never_shows_its_typical_times(periods, client, frozen_now):
    building = make_building(typical_open_time=time(7, 17), typical_close_time=time(22, 43))
    frozen_now(at(10, 20, 22, 20))  # changes soon, so every label is on the page
    content = client.get(reverse("building_detail", args=[building.pk])).content.decode()
    assert "cc-access--open" in content
    assert "Changes soon: restricted within 30 minutes" in content
    for fragment in ("7:17", "07:17", "22:43", "10:43"):
        assert fragment not in content


@_PLAIN_STATIC_STORAGE
def test_not_published_building_page_says_so(periods, client):
    building = make_building(access_schedule_status="not_published")
    content = client.get(reverse("building_detail", args=[building.pk])).content.decode()
    assert "Access schedule not published" in content
    assert "cc-access--unknown" in content

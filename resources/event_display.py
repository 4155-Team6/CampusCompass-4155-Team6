"""Event display rules (Phase 7A, Group B): how events read on every page.

These are presentation rules only: the 7-day map window, day labels, the
time column, location text, capacity text and day grouping, as set out in
docs/pipeline/group-b/10-phase7-plan.md §3.2. Business rules (who may see
an event, capacity and waitlist logic, counts) are Group A's; these helpers
only format values they are handed.

They take plain values or any object with ``start_time`` / ``end_time``
attributes, so they work on Group A's ``Event`` once it exists and on test
doubles shaped like ``seed_demo_data.EVENTS`` until then. Every displayed
time is in the site's ``TIME_ZONE`` (America/New_York) via
``timezone.localtime``.
"""

import datetime
from dataclasses import dataclass, field

from django.utils import timezone
from django.utils.dateformat import format as date_format

# Events count as "this week" on the map (and the tab's "This week" chip)
# when they haven't ended and start within this window.
EVENT_MAP_WINDOW = datetime.timedelta(days=7)

ACTIVE = "active"
CANCELLED = "cancelled"

NO_LOCATION_TEXT = "Location to be announced"


def in_map_window(start, end, status, now):
    """True when an event belongs on the map: active, not yet ended, and
    starting before ``now + EVENT_MAP_WINDOW``. Ongoing events count."""
    return status == ACTIVE and end > now and start < now + EVENT_MAP_WINDOW


def day_label(day, today):
    """The day heading: "Today · Wed 14 Oct", "Tomorrow · Thu 15 Oct", or
    "Fri 16 Oct". A day in a different year from ``today`` gets the year
    ("Fri 16 Oct 2025"), which matters for the past events section."""
    text = date_format(day, "D j M")
    if day.year != today.year:
        text += f" {day.year}"
    if day == today:
        return f"Today · {text}"
    if day == today + datetime.timedelta(days=1):
        return f"Tomorrow · {text}"
    return text


def time_parts(moment):
    """The time column as two parts, ("6:00", "PM"), in campus time."""
    local = timezone.localtime(moment)
    return date_format(local, "g:i"), date_format(local, "A")


def location_text(building_name, location_detail):
    """ "Woodward Hall 130", the building alone, the detail alone, or
    "Location to be announced" when neither is set."""
    parts = [part.strip() for part in (building_name, location_detail) if part and part.strip()]
    return " ".join(parts) if parts else NO_LOCATION_TEXT


def capacity_text(
    *,
    capacity,
    waitlist_cap,
    registered_count,
    waitlisted_count,
    status=ACTIVE,
    ended=False,
):
    """How full an event is, in the words of the design reference.

    Checked in order: cancelled -> "Cancelled"; ended -> "<N> went" (owner
    question Q-7.4 may drop this); no cap -> "no cap"; room left -> "12 of
    30 going"; full with no waitlist -> "full"; waitlist has room -> "full,
    3 on waitlist"; otherwise "full, waitlist full". ``registered_count``
    and ``waitlisted_count`` are Group A's counts (A-E3); counts above the
    cap (an officer admitted someone past it) are shown as they are.
    """
    if status == CANCELLED:
        return "Cancelled"
    if ended:
        return f"{registered_count} went"
    if capacity is None:
        return "no cap"
    if registered_count < capacity:
        return f"{registered_count} of {capacity} going"
    if not waitlist_cap:
        return "full"
    if waitlisted_count < waitlist_cap:
        return f"full, {waitlisted_count} on waitlist"
    return "full, waitlist full"


@dataclass
class DayGroup:
    """One day heading on the Events tab and the events under it."""

    day: datetime.date
    label: str
    events: list = field(default_factory=list)


def group_by_day(events, today, *, newest_first=False):
    """Group events by their local start date.

    Returns a list of ``DayGroup``. Groups ascend by date and rows within a
    day by start time; ``newest_first=True`` reverses both, which is how the
    Events tab lists them (master plan: "newest day first", owner decision
    2026-10-05). ``today`` is the campus-local date used for the labels.
    """
    ordered = sorted(events, key=lambda event: event.start_time, reverse=newest_first)
    groups = []
    for event in ordered:
        day = timezone.localtime(event.start_time).date()
        if not groups or groups[-1].day != day:
            groups.append(DayGroup(day=day, label=day_label(day, today)))
        groups[-1].events.append(event)
    return groups

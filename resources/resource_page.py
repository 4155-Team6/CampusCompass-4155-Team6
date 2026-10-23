"""What the resource page shows beyond the resource itself (Phase 19c, Group B).

Read-only presentation helpers. The page's tips come from ``tip_display`` and its
events from ``events.upcoming_events_at_resource``; nothing here writes, ranks or
filters tips, and nothing touches a model. Two rules the page follows:

- A building's contact details are admin-only (the report queue), so they never
  reach this page, and a resource's own structured open/close times are never
  shown to students. The live status pill comes from the building's door access,
  which the map already publishes.
- Door access is labelled "Access", never "Hours" (master plan, Phase 13).
"""

from datetime import datetime, time, timedelta
from itertools import groupby

from django.utils import dateformat, timezone

from .access import access_now
from .crowd import crowd_label, place_crowd
from .models import BuildingAccessWindow, Tip
from .service_status import service_status

TABS = ("overview", "hours", "events", "reports")
DEFAULT_TAB = "overview"
EVENTS_THIS_WEEK_DAYS = 7
EVENTS_THIS_WEEK_SHOWN = 3
# Showtimes (Phase 18 task 10): today and the next six days.
SHOWTIMES_DAYS = 7

# Category.icon_key -> the pill/tile tone the redesign has (rest, food, quiet).
TONE_BY_ICON = {"armchair": "rest", "tools-kitchen-2": "food", "books": "quiet"}
TONE_BY_AVAILABILITY = {"empty": "rest", "moderate": "food", "full": "warn"}
TONE_BY_ACCESS = {"open": "rest", "id_required": "food", "restricted": "warn"}


def clean_tab(value):
    """``?tab=`` if it names a tab, else the default. Never raises on junk."""
    return value if value in TABS else DEFAULT_TAB


def type_pill(resource):
    """The resource's first category as ``{"label", "tone", "icon"}``, or None."""
    category = next(iter(resource.categories.all()), None)
    if category is None:
        return None
    return {
        "label": category.name,
        "tone": TONE_BY_ICON.get(category.icon_key, "mute"),
        "icon": category.icon_key,
    }


def availability_banner(active_tips):
    """The newest live availability tip as a banner, or None.

    ``active_tips`` is ``tip_display.tips_for_page`` output (active only, newest
    first), so an expired or resolved tip can never become the banner.
    """
    for tip in active_tips:
        if tip.tip_type == Tip.TipType.AVAILABILITY and tip.availability_signal:
            return {
                "label": crowd_label(tip.availability_signal),
                "tone": TONE_BY_AVAILABILITY.get(tip.availability_signal, "mute"),
                "created_at": tip.created_at,
                "text": tip.text,
            }
    return None


def building_access(building, now):
    """A building's door access right now: the one function the building page, the resource page
    and (through ``access_status_payload``) the map all answer from; ``access.access_now`` decides.

    ``label`` is None when the access is unknown; ``schedule_status`` is then the model's own
    wording ("Access schedule not published", "Unknown"...). Door access is labelled "Access",
    never "Hours". Clock times appear only from published windows (``windows``,
    ``next_change_at``); ``context`` and ``note`` carry the holiday / break / window note.
    """
    service = service_status(building, now)
    if service is not None:
        # No published door schedule: the facility's own hours, never the word "Restricted".
        return {
            "kind": "service",
            "heading": "Hours",
            "level": None,
            "label": service["label"],
            "tone": service["tone"],
            "windows": [
                {"label": "Open", "start": start, "end": end, "note": ""}
                for start, end in service["windows"]
            ],
            "next_change_at": None,
            "changes_soon": False,
            "schedule_status": building.get_access_schedule_status_display(),
            "context": "From the facility's own hours, not a door-access schedule.",
            "note": "",
        }
    status = access_now(building, now)
    level_label = BuildingAccessWindow.AccessLevel(status.level).label if status.level else None
    # With no published windows, access falls back to the building's typical open and
    # close times, which are never shown to students: keep the level, drop every time.
    show_times = status.basis != "typical_hours"
    return {
        "kind": "door",
        "heading": "Access",
        "level": status.level,
        "label": level_label,
        "tone": TONE_BY_ACCESS.get(status.level, "mute"),
        "windows": [
            {
                "label": BuildingAccessWindow.AccessLevel(span.level).label,
                "start": span.start,
                "end": span.end,
                "note": span.note,
            }
            for span in (status.today_windows if show_times else [])
        ],
        "next_change_at": status.next_change_at if show_times else None,
        "changes_soon": status.changes_soon,
        "schedule_status": building.get_access_schedule_status_display(),
        "context": _access_context(status),
        "note": status.note if show_times else "",
    }


def _access_context(status):
    """Which schedule the answer came from, when it is not the regular term (holiday / break)."""
    if status.basis == "holiday":
        return f"{status.period_name or 'University holiday'}: every building is restricted."
    if status.basis == "break":
        name = status.period_name or "Break"
        if status.unconfirmed:
            return f"{name} schedule (assumed: the access page does not confirm this break)."
        return f"{name} schedule."
    return ""


def door_access(resource, now):
    """The resource's building's door access, or None when it has no building."""
    if resource.building is None:
        return None
    return building_access(resource.building, now)


def status_pill(access):
    """The header's live status pill from door access, or None when unknown."""
    if not access or not access["label"]:
        return None
    return {"label": access["label"], "tone": access["tone"]}


def events_this_week(upcoming_events, now):
    """The first few of ``upcoming_events`` starting within a week of ``now``."""
    horizon = now + timedelta(days=EVENTS_THIS_WEEK_DAYS)
    soon = [event for event in upcoming_events if event.start_time <= horizon]
    return soon[:EVENTS_THIS_WEEK_SHOWN]


def runtime_text(minutes):
    """104 -> "1 hr 44 min", 120 -> "2 hr", 45 -> "45 min", unknown -> ""."""
    if not minutes:
        return ""
    hours, rest = divmod(minutes, 60)
    parts = ([f"{hours} hr"] if hours else []) + ([f"{rest} min"] if rest else [])
    return " ".join(parts)


def _day_label(day, today):
    if day == today:
        return "Today"
    if day == today + timedelta(days=1):
        return "Tomorrow"
    return dateformat.format(day, "D, M j")


def showtimes(resource, now):
    """The coming week's showtimes at ``resource``, grouped by day, or None
    when the resource has no screenings at all (Phase 18 task 10).

    A showtime is listed from ``now`` (one that has started is gone) until the
    start of the seventh day after today, local time. Returns a list of
    ``{"label", "rows"}`` (label "Today", "Tomorrow" or "Fri, Oct 24"), each row
    ``{"time", "title", "rating", "runtime", "synopsis"}``; an empty list when
    every screening is outside the week. Two queries however many showtimes.
    Screenings are not events, so nothing here touches the Events tab.
    """
    if not resource.screenings.exists():
        return None
    today = timezone.localtime(now).date()
    until = timezone.make_aware(datetime.combine(today + timedelta(days=SHOWTIMES_DAYS), time.min))
    week = resource.screenings.filter(start_time__gte=now, start_time__lt=until).order_by(
        "start_time", "title"
    )
    return [
        {
            "label": _day_label(day, today),
            "rows": [
                {
                    "time": screening.start_time,
                    "title": screening.title,
                    "rating": screening.rating,
                    "runtime": runtime_text(screening.runtime_minutes),
                    "synopsis": screening.synopsis,
                }
                for screening in day_screenings
            ],
        }
        for day, day_screenings in groupby(
            week, key=lambda screening: timezone.localtime(screening.start_time).date()
        )
    ]


def build_resource_page(resource, *, tab, active_tips, upcoming_events, tip_cap, now=None):
    """Everything resource_detail.html needs besides what the view already passes.

    ``active_tips`` is the unfiltered active list (the ``?type=`` filter only
    narrows the list shown, not the banner or the count); ``tip_cap`` is the page
    size, so a full page can be shown as "10+".
    """
    now = now or timezone.now()
    access = door_access(resource, now)
    return {
        "tab": clean_tab(tab),
        "type_pill": type_pill(resource),
        "availability_banner": availability_banner(active_tips),
        "crowd": place_crowd(resource=resource, now=now),
        "tip_total": len(active_tips),
        "tip_total_capped": len(active_tips) >= tip_cap,
        "door_access": access,
        "status_pill": status_pill(access),
        "events_this_week": events_this_week(upcoming_events, now),
        "showtimes": showtimes(resource, now),
    }

"""What the resource page shows beyond the resource itself (Phase 19c, Group B).

Read-only presentation helpers. The page's tips come from ``tip_display`` and its
events from ``events.upcoming_events_at_resource``; nothing here writes, ranks or
filters tips, and nothing touches a model. Two rules the page follows:

- A building's contact details are admin-only (the report queue), so they never
  reach this page, and a resource's own structured open/close times are never
  shown to students. The live status pill comes from the building's door access,
  which the map already publishes.
- Door access is labelled "Access", never "Hours" (master plan, Phase 13).

Showtimes (Phase 18 task 10): a place with upcoming ``Screening`` rows (the Student
Union Theater) gets a Showtimes tab, which is then its default tab, and a "Next
showing" card in the side column. Other places never show the tab.
"""

from datetime import timedelta

from django.utils import timezone

from .access import access_now
from .models import BuildingAccessWindow, Tip

TABS = ("overview", "hours", "events", "reports")
DEFAULT_TAB = "overview"
SHOWTIMES_TAB = "showtimes"  # only on a place that has upcoming showtimes
SHOWTIMES_DAYS = 7
EVENTS_THIS_WEEK_DAYS = 7
EVENTS_THIS_WEEK_SHOWN = 3

# Category.icon_key -> the pill/tile tone the redesign has (rest, food, quiet).
TONE_BY_ICON = {"armchair": "rest", "tools-kitchen-2": "food", "books": "quiet"}
TONE_BY_AVAILABILITY = {"empty": "rest", "moderate": "food", "full": "warn"}
TONE_BY_ACCESS = {"open": "rest", "id_required": "food", "restricted": "warn"}


def clean_tab(value, *, showtimes=False):
    """``?tab=`` if it names a tab, else the default. Never raises on junk.

    With ``showtimes`` (the place has upcoming showtimes) the Showtimes tab also
    exists and is the default.
    """
    if showtimes and value == SHOWTIMES_TAB:
        return SHOWTIMES_TAB
    if value in TABS:
        return value
    return SHOWTIMES_TAB if showtimes else DEFAULT_TAB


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
                "label": tip.get_availability_signal_display().split(" — ")[0],
                "tone": TONE_BY_AVAILABILITY.get(tip.availability_signal, "mute"),
                "created_at": tip.created_at,
                "text": tip.text,
            }
    return None


def door_access(resource, now):
    """The resource's building's door access, or None when it has no building.

    ``label`` is None when the building's access is unknown; ``schedule_status``
    is then the model's own wording ("Access schedule not published", "Unknown"...).
    """
    building = resource.building
    if building is None:
        return None
    status = access_now(building, now)
    level_label = BuildingAccessWindow.AccessLevel(status.level).label if status.level else None
    # With no published windows, access falls back to the building's typical open and
    # close times, which are never shown to students: keep the level, drop every time.
    show_times = status.basis != "typical_hours"
    return {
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
    }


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


def upcoming_screenings(resource, now=None):
    """``resource``'s showtimes that have not started yet, within
    ``SHOWTIMES_DAYS`` of ``now``, soonest first. A list (one query)."""
    now = now or timezone.now()
    return list(
        resource.screenings.filter(
            start_time__gte=now, start_time__lt=now + timedelta(days=SHOWTIMES_DAYS)
        ).order_by("start_time", "title")
    )


def runtime_label(minutes):
    """``112`` -> "1 h 52 min", ``45`` -> "45 min", ``None`` -> ""."""
    if not minutes:
        return ""
    hours, rest = divmod(minutes, 60)
    if not hours:
        return f"{rest} min"
    return f"{hours} h {rest} min" if rest else f"{hours} h"


def showtimes_by_day(screenings, now=None):
    """``screenings`` (soonest first) grouped for the Showtimes tab: one entry per
    local day (``label`` is "Today", "Tomorrow" or "Thu, Oct 23"), and within it
    one entry per film, in order of its first showing that day, with every start
    time. Nothing is queried."""
    today = timezone.localdate(now or timezone.now())
    days = []
    for screening in screenings:
        day = timezone.localdate(screening.start_time)
        if not days or days[-1]["date"] != day:
            if day == today:
                label = "Today"
            elif day == today + timedelta(days=1):
                label = "Tomorrow"
            else:
                label = f"{day:%a}, {day:%b} {day.day}"
            days.append({"date": day, "label": label, "films": {}})
        films = days[-1]["films"]
        if screening.title not in films:
            films[screening.title] = {
                "title": screening.title,
                "rating": screening.rating,
                "runtime": runtime_label(screening.runtime_minutes),
                "synopsis": screening.synopsis,
                "times": [],
            }
        films[screening.title]["times"].append(screening.start_time)
    for day in days:
        day["films"] = list(day["films"].values())
    return days


def build_resource_page(
    resource, *, tab, active_tips, upcoming_events, tip_cap, screenings=(), now=None
):
    """Everything resource_detail.html needs besides what the view already passes.

    ``active_tips`` is the unfiltered active list (the ``?type=`` filter only
    narrows the list shown, not the banner or the count); ``tip_cap`` is the page
    size, so a full page can be shown as "10+". ``screenings`` is
    ``upcoming_screenings`` output; with any, the page gets the Showtimes tab.
    """
    now = now or timezone.now()
    access = door_access(resource, now)
    screenings = list(screenings)
    return {
        "tab": clean_tab(tab, showtimes=bool(screenings)),
        "showtimes": showtimes_by_day(screenings, now),
        "next_showing": screenings[0] if screenings else None,
        "type_pill": type_pill(resource),
        "availability_banner": availability_banner(active_tips),
        "tip_total": len(active_tips),
        "tip_total_capped": len(active_tips) >= tip_cap,
        "door_access": access,
        "status_pill": status_pill(access),
        "events_this_week": events_this_week(upcoming_events, now),
    }

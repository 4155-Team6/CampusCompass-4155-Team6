"""Data for the My events page (Phase 20k, docs/redesign/My-Events.dc.html), read-only.

Everything the page shows comes from two queries (the viewer's registrations and the events they
host), sorted and grouped here in Python, so the number of queries does not grow with the number of
events. A cancelled or archived event is not listed. A hosted event is one row marked Hosting even if
the host also holds a registration for it.
"""

import calendar
from dataclasses import dataclass
from datetime import timedelta

from django.utils import timezone

from .list_search import clean_query, matches
from .models import Event, EventRegistration

TABS = ("upcoming", "hosting", "past", "waitlist")
PAST_LIMIT = 100  # the Past tab shows the most recent ones, not a lifetime of them
LIVE = [Event.Status.ACTIVE]
Status = EventRegistration.Status


@dataclass
class Row:
    """One line of the page: the event, the viewer's registration (or None for a pure host), and
    what to show beside it. ``kind`` is hosting, waitlisted, invited, registered or completed."""

    event: Event
    registration: EventRegistration | None
    kind: str

    @property
    def waitlist_position(self):
        return self.registration.waitlist_position if self.registration else None


def _rows(user):
    """Every live event the viewer registered for, was invited to, or hosts, as ``Row`` s."""
    registrations = (
        EventRegistration.objects.filter(
            user=user,
            status__in=[Status.REGISTERED, Status.WAITLISTED, Status.INVITED, Status.COMPLETED],
            event__status__in=LIVE,
        )
        .select_related("event", "event__club", "event__building", "event__resource")
        .order_by("event__start_time")
    )
    rows = {}
    for registration in registrations:
        rows[registration.event_id] = Row(registration.event, registration, registration.status)
    hosted = (
        Event.objects.filter(created_by=user, status__in=LIVE)
        .select_related("club", "building", "resource")
        .order_by("start_time")
    )
    for event in hosted:
        previous = rows.get(event.pk)
        rows[event.pk] = Row(event, previous.registration if previous else None, "hosting")
    return list(rows.values())


def _matches_search(row, query):
    """Whether the event's title, club or place has every word of ``query``."""
    event = row.event
    return matches(
        query,
        event.title,
        event.club.name if event.club_id else "",
        event.building.name if event.building_id else "",
        event.resource.name if event.resource_id else "",
        event.location_detail,
    )


def _group(rows, today):
    """Rows (soonest first) into Today, This week (the next six days) and Later, by local date.
    Empty groups are left out."""
    week_end = today + timedelta(days=7)
    groups = {"Today": [], "This week": [], "Later": []}
    for row in rows:
        day = timezone.localtime(row.event.start_time).date()
        if day <= today:
            groups["Today"].append(row)
        elif day < week_end:
            groups["This week"].append(row)
        else:
            groups["Later"].append(row)
    return [{"label": label, "rows": found} for label, found in groups.items() if found]


def _month_grid(rows, today):
    """The current month as Monday-first weeks of ``{"day", "today", "busy", "other"}``: ``busy``
    is a day the viewer is registered for, waitlisted on, or hosting something."""
    busy = {
        timezone.localtime(row.event.start_time).date()
        for row in rows
        if row.kind in ("hosting", "registered", "waitlisted", "completed")
    }
    weeks = calendar.Calendar(firstweekday=0).monthdatescalendar(today.year, today.month)
    return [
        [
            {
                "day": day.day,
                "today": day == today,
                "busy": day in busy,
                "other": day.month != today.month,
            }
            for day in week
        ]
        for week in weeks
    ]


def my_events_context(user, tab, query="", now=None):
    """The context for ``my_events``: the selected ``tab``, the tab counts, that tab's rows (grouped
    by day for Upcoming, Hosting and Waitlist; newest first for Past), the month grid, and
    ``is_new`` (nothing at all yet, for the first-time empty state). ``query`` narrows every tab (and
    its count) to events whose title, club or place has all its words; the month grid stays whole.
    """
    now = now or timezone.now()
    today = timezone.localdate(now)
    tab = tab if tab in TABS else "upcoming"
    rows = _rows(user)
    query = clean_query(query)
    found = [row for row in rows if _matches_search(row, query)] if query else rows
    upcoming = [row for row in found if row.event.end_time >= now]
    # Past is what you attended or hosted: an invite or a waitlist spot that never came through is not.
    past = [
        row
        for row in found
        if row.event.end_time < now and row.kind in ("hosting", "registered", "completed")
    ]
    by_tab = {
        # An invite still waiting is upcoming; a waitlist spot is both Upcoming and Waitlist.
        "upcoming": upcoming,
        "hosting": [row for row in upcoming if row.kind == "hosting"],
        "waitlist": [row for row in upcoming if row.kind == "waitlisted"],
        "past": sorted(past, key=lambda row: row.event.start_time, reverse=True)[:PAST_LIMIT],
    }
    return {
        "tab": tab,
        "query": query,
        "counts": {name: len(found) for name, found in by_tab.items() if name != "past"},
        "groups": [] if tab == "past" else _group(by_tab[tab], today),
        "past_rows": by_tab["past"] if tab == "past" else [],
        "shown": len(by_tab[tab]),
        "is_new": not rows,
        "month_label": today.strftime("%B"),
        "month_grid": _month_grid(rows, today),
        "now": now,
    }

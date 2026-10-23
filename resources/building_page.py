"""Extra data for the building page (Phase 20a, Group B), the way ``resource_page`` serves the
resource page: tabs, the availability banner, the side column's events and the door-access pill.

Door access comes from ``resource_page.building_access``, so the building page, the resource page
and the map answer from one result. The building's contact is admin-only and is never read here.
"""

from django.utils import timezone

from .crowd import place_crowd
from .events import upcoming_events_for
from .resource_page import availability_banner, building_access, events_this_week, status_pill

TABS = ("overview", "inside", "hours", "events", "reports")
DEFAULT_TAB = "overview"
BUILDING_EVENTS_SHOWN = 10


def clean_tab(value):
    """``?tab=`` if it names a tab, else the default. Never raises on junk."""
    return value if value in TABS else DEFAULT_TAB


def upcoming_events_at_building(user, building, *, now=None, limit=BUILDING_EVENTS_SHOWN):
    """The next events held at ``building`` that ``user`` may see, soonest first. The same
    visibility rules as every events list (``upcoming_events_for``)."""
    return list(
        upcoming_events_for(user, now=now)
        .filter(building=building)
        .select_related("club")
        .order_by("start_time", "id")[:limit]
    )


def build_building_page(building, *, user, tab, active_tips, tip_cap, now=None):
    """Everything building_detail.html needs besides what the view already passes.

    ``active_tips`` is the unfiltered active list (the ``?type=`` filter only narrows the list
    shown, not the banner or the count); ``tip_cap`` is the page size, so a full page reads "10+".
    """
    now = now or timezone.now()
    access = building_access(building, now)
    upcoming = upcoming_events_at_building(user, building, now=now)
    return {
        "tab": clean_tab(tab),
        "availability_banner": availability_banner(active_tips),
        "crowd": place_crowd(building=building, now=now),
        "tip_total": len(active_tips),
        "tip_total_capped": len(active_tips) >= tip_cap,
        "door_access": access,
        "status_pill": status_pill(access),
        "upcoming_events": upcoming,
        "events_this_week": events_this_week(upcoming, now),
    }

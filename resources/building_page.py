"""Extra data for the building page (Phase 20a, Group B), the way ``resource_page`` serves the
resource page: tabs, the availability banner, the side column's events and the door-access pill.

Door access comes from ``resource_page.building_access``, so the building page, the resource page
and the map answer from one result. The building's contact is admin-only and is never read here.
"""

from datetime import date

from django.urls import reverse
from django.utils import timezone

from . import rooms
from .crowd import place_crowd
from .events import upcoming_events_for
from .resource_page import availability_banner, building_access, events_this_week, status_pill
from .room_rules import DEMO_RESERVATION_LABEL, DEMO_ROOMS_NOTE, ROOM_PLACEHOLDER_LABEL

TABS = ("overview", "inside", "hours", "events", "rooms", "reports")
DEFAULT_TAB = "overview"
BUILDING_EVENTS_SHOWN = 10
MY_ROOMS_SHOWN = 3  # "My study rooms" shows the next three; the rest are behind "Show all"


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


def _day_label(day: date, today: date) -> str:
    if day == today:
        return "Today"
    if (day - today).days == 1:
        return "Tomorrow"
    return f"{day:%a}, {day:%b} {day.day}"


def rooms_tab_context(building, *, user, day_raw, now, form_state=None, move_id=None):
    """What the Study rooms tab shows: the day picker, each active room as a row of slot chips,
    and the viewer's own upcoming bookings.

    ``day_raw`` is the ``?day=`` text; anything that is not a bookable day falls back to today.
    ``move_id`` is ``?move=``: the viewer's own booking they are moving, if it is one of theirs and
    still upcoming; the chips then pick the new first slot instead of a new booking.
    ``form_state`` carries a refused booking back to its room: ``{"errors": {room id: message},
    "picked": {room id: set of slot values}}``, so the row keeps what was ticked.
    """
    form_state = form_state or {}
    today = rooms.local_today(now)
    days = rooms.bookable_days(now)
    try:
        day = date.fromisoformat(day_raw or "")
    except ValueError:
        day = today
    if day not in days:
        day = today
    mine = (
        list(rooms.upcoming_bookings(user, now=now))
        if getattr(user, "is_authenticated", False)
        else []
    )
    moving = next((b for b in mine if str(b.pk) == str(move_id)), None)
    room_day = rooms.open_rooms(building, day, user=user, now=now)
    errors, picked = form_state.get("errors", {}), form_state.get("picked", {})
    join_links = form_state.get("join_links", {})
    rows = []
    for availability in room_day.rooms:
        chosen = picked.get(availability.room.pk, set())
        slots = [
            {
                "start": slot.start,
                "end": slot.end,
                "state": slot.state,
                "value": slot.start.isoformat(),
                "checked": slot.start.isoformat() in chosen,
                "booking_id": slot.booking_id,
                "next_day": slot.start.date() != day,
            }
            for slot in availability.slots
        ]
        rows.append(
            {
                "room": availability.room,
                "slots": slots,
                "has_free": any(slot["state"] == rooms.SlotState.FREE for slot in slots),
                "hosted": sorted({slot["booking_id"] for slot in slots if slot["booking_id"]}),
                "error": errors.get(availability.room.pk, ""),
                "join_instead": join_links.get(availability.room.pk),
                "sessions": availability.sessions,
            }
        )
    signed_in = getattr(user, "is_authenticated", False)
    my_rooms = rooms.my_study_rooms(user, now=now) if signed_in else []
    return {
        "room_days": [(d.isoformat(), _day_label(d, today)) for d in days],
        "room_day": day,
        "room_day_label": _day_label(day, today),
        "room_placeholder": room_day.placeholder,
        "room_rows": rows,
        "room_rows_closed": bool(rows) and not any(row["slots"] for row in rows),
        "room_has_demo": any(row["room"].is_demo for row in rows),
        "my_room_bookings": mine if signed_in else [],
        "my_study_rooms": my_rooms,
        "my_rooms_first": my_rooms[:MY_ROOMS_SHOWN],
        "my_rooms_rest": my_rooms[MY_ROOMS_SHOWN:],
        "moving": moving,
        "hosted_today": {b.pk: b for b in mine},
        "rooms_as_of": now,
        "rooms_next": f"{reverse('building_detail', args=[building.pk])}?tab=rooms#tabs",
        "demo_label": DEMO_RESERVATION_LABEL,
        "demo_note": DEMO_ROOMS_NOTE,
        "placeholder_label": ROOM_PLACEHOLDER_LABEL,
    }


def build_building_page(
    building,
    *,
    user,
    tab,
    active_tips,
    tip_cap,
    now=None,
    day_raw="",
    room_form_state=None,
    move_id=None,
):
    """Everything building_detail.html needs besides what the view already passes.

    ``active_tips`` is the unfiltered active list (the ``?type=`` filter only narrows the list
    shown, not the banner or the count); ``tip_cap`` is the page size, so a full page reads "10+".
    """
    now = now or timezone.now()
    access = building_access(building, now)
    upcoming = upcoming_events_at_building(user, building, now=now)
    tab = clean_tab(tab)
    has_rooms = building.study_rooms.filter(is_active=True).exists()
    extra = {}
    if tab == "rooms" and has_rooms:
        extra = rooms_tab_context(
            building,
            user=user,
            day_raw=day_raw,
            now=now,
            form_state=room_form_state,
            move_id=move_id,
        )
    return {
        **extra,
        "has_rooms": has_rooms,
        "tab": tab,
        "availability_banner": availability_banner(active_tips),
        "crowd": place_crowd(building=building, now=now),
        "tip_total": len(active_tips),
        "tip_total_capped": len(active_tips) >= tip_cap,
        "door_access": access,
        "status_pill": status_pill(access),
        "upcoming_events": upcoming,
        "events_this_week": events_this_week(upcoming, now),
    }

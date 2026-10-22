"""Service-hours status for buildings with no published door schedule (Phase 20f).

A building the Building Access Schedule page does not list (``SEEDED_NOT_ON_ACCESS_PAGE``: Belk
Gymnasium, the library, Cone, Barnhardt, Prospector...) has no door-access windows, so
``access.access_now`` falls back to its typical open/close times and reports "Restricted" outside
them. "Restricted" is the door schedule's word for a building that publishes one. For these
buildings the page and map say what students want to know instead, from the facility's own hours in
``service_hours_data``: Open now, Closed, or Reservation only (Belk on weekends and during breaks).

Read-only and query-free. A building with a published door schedule, or with no service hours on
file, gets None and keeps the door-access wording.
"""

from datetime import time

from django.utils import timezone

from . import service_hours_data
from .models import Building

OPEN, CLOSED, RESERVATION_ONLY = "open", "closed", "reservation_only"
LABELS = {OPEN: "Open now", CLOSED: "Closed", RESERVATION_ONLY: "Reservation only"}
# The same tone tokens the rest of the pages use: open green, closed grey, reservation amber.
TONES = {OPEN: "rest", CLOSED: "mute", RESERVATION_ONLY: "food"}


def _clock(value: str) -> time:
    """ "16:00" -> time(16, 0); a "00:00" close is midnight, the end of the day."""
    hours, minutes = value.split(":")
    return time(int(hours), int(minutes))


def _spans(windows):
    """Today's windows as ``[(start, end)]`` times, a midnight close as the end of the day."""
    spans = []
    for start, end in windows:
        close = _clock(end)
        spans.append((_clock(start), time.max if close == time.min else close))
    return spans


def service_status(building, at=None):
    """``{"state", "label", "tone", "windows"}`` for ``building`` at ``at``, or None when the
    building is not one of these (it has a published door schedule, or no service hours on file).
    ``windows`` is today's walk-in windows as ``[(start, end)]`` times."""
    if building.access_schedule_status == Building.AccessScheduleStatus.PUBLISHED:
        return None
    if building.name not in service_hours_data.FACILITY_HOURS:
        return None
    if building.typical_open_time is None or building.typical_close_time is None:
        # Only a building that would otherwise fall back to typical hours (and so be called
        # "Restricted" outside them) is changed; one with no typical hours already claims nothing.
        return None
    local = timezone.localtime(at or timezone.now())
    day = local.date()
    spans = _spans(service_hours_data.windows_for(building.name, day))
    if any(start <= local.time() < end for start, end in spans):
        state = OPEN
    elif service_hours_data.is_reservation_only(building.name, day):
        state = RESERVATION_ONLY
    else:
        state = CLOSED
    return {"state": state, "label": LABELS[state], "tone": TONES[state], "windows": spans}


def service_payload(status):
    """``status`` as map JSON: times as "HH:MM"; None stays None."""
    if status is None:
        return None
    return {
        "state": status["state"],
        "label": status["label"],
        "tone": status["tone"],
        "windows": [
            {"start": start.strftime("%H:%M"), "end": end.strftime("%H:%M")}
            for start, end in status["windows"]
        ],
    }

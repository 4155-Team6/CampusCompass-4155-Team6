"""How crowded a place is: the one place that answers it (Phase 20d, "Not full" and the crowd dot).

What is stored: a student's availability tip (``Tip`` with ``tip_type="availability"``) carries
``availability_signal`` (``empty``, ``moderate`` or ``full``), an ``expires_at`` set when it was posted
(3 hours by default, confirms add 30 minutes, never past 6 hours: ``tips.TIP_LIFETIMES``) and a
``status``. Nothing else holds crowding. A parking lot is different: its fullness is simulated from
``ParkingFacility.occupied_spaces`` / ``total_spaces`` (``parking_display``), not from tips.

How it is read: a tip counts only while it is ``status="active"`` and not expired as of now
(``Tip.objects.active``). A place's crowd is its newest such tip (ties go to the later row), a resource
by tips about that resource, a building only by tips about the building itself. No live tip means no
signal: the place is neither hidden by the "Not full" filter nor given a dot.

``tips.latest_signals`` (what ranking reads), ``tip_display.crowd_by_place`` (the map's dot and chip)
and the detail pages all come through ``live_signals`` below, so ranking, the filter and the dot cannot
disagree about a place.
"""

from django.utils import timezone

from .models import Tip

EMPTY, MODERATE, FULL = "empty", "moderate", "full"

# The words for each level, on the dot and the detail banner. The model's own wording
# ("Empty — plenty of space") stays in the tip form; these are what a student reads on a place.
CROWD_LABELS = {EMPTY: "Quiet", MODERATE: "Moderate", FULL: "Busy"}


def crowd_label(level):
    """ "Quiet", "Moderate" or "Busy" for a signal; None for no signal or an unknown value."""
    return CROWD_LABELS.get(level)


def crowd_info(level, *, age_minutes=None):
    """``{"level", "label", "name", "age_minutes"}`` for the dot, or None when there is no live
    signal. ``name`` is the accessible name ("Crowding: Quiet"); the dot's colour is decoration and
    the label carries the meaning."""
    label = crowd_label(level)
    if label is None:
        return None
    return {
        "level": level,
        "label": label,
        "name": f"Crowding: {label}",
        "age_minutes": age_minutes,
    }


def is_full(level) -> bool:
    """True when a tip-based signal says full. No signal (None) is not full."""
    return level == FULL


def parking_is_full(availability) -> bool:
    """True for a tracked parking lot with no free space: ``parking_display.parking_availability``'s
    ``full``. An untracked lot, or one that is only nearly full, is never full here."""
    return bool(availability and availability.get("full"))


def _live_tips(now):
    """Every availability tip that counts right now (``active`` and not expired), newest first, ties
    by the later row. The one rule for what is live; ``live_signals`` and ``place_crowd`` both read it.
    """
    return (
        Tip.objects.active(now=now)
        .filter(tip_type=Tip.TipType.AVAILABILITY)
        .order_by("-created_at", "-id")
    )


def place_crowd(*, resource=None, building=None, now=None):
    """``crowd_info`` for one place (a resource, or a building by its own tips alone), with how many
    whole minutes ago it was reported; None with no live tip. One query. For a detail page header.
    """
    now = now or timezone.now()
    tips = _live_tips(now)
    if resource is not None:
        tips = tips.filter(resource_id=resource.pk)
    elif building is not None:
        tips = tips.filter(building_id=building.pk, resource__isnull=True)
    else:
        return None
    row = tips.values_list("availability_signal", "created_at").first()
    if row is None:
        return None
    signal, created_at = row
    return crowd_info(signal, age_minutes=max(0, int((now - created_at).total_seconds() // 60)))


def live_signals(*, resource_ids=None, now=None):
    """``(by_resource, by_building)``, each ``{id: (signal, created_at)}`` for every place with a live
    availability tip, in one query. ``resource_ids`` narrows the query to those resources (ranking
    passes the ones it is scoring); the building side is every building with a tip about itself
    alone (a tip that names a resource is that resource's, never its building's).

    Newest tip first, ties by the later row, so the first tip seen per place is its signal. An expired
    or resolved tip is not live and is never seen here."""
    now = now or timezone.now()
    tips = _live_tips(now)
    if resource_ids is not None:
        tips = tips.filter(resource_id__in=resource_ids)
    rows = tips.values_list("building_id", "resource_id", "availability_signal", "created_at")
    by_resource, by_building = {}, {}
    for building_id, resource_id, signal, created_at in rows:
        if resource_id is not None:
            by_resource.setdefault(resource_id, (signal, created_at))
        elif building_id is not None:
            by_building.setdefault(building_id, (signal, created_at))
    return by_resource, by_building

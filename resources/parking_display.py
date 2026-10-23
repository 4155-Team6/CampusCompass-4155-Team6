"""Read-side helper for showing parking availability (Phase 8 task 3, Group B).

Group A's ``resources/parking.py`` owns the numbers: its
``step_parking_occupancy`` command moves each tracked facility's
``occupied_spaces`` along a simulated time-of-day curve. This module only
turns a facility's ``total_spaces`` / ``occupied_spaces`` into what the map
shows, so the copy and the fullness levels live in one place and can be
tested without a browser.

Every figure built here is simulated, never live, and the map labels it so
(Phase 8 acceptance: "every displayed availability figure carries a visible
'simulated' label"). A facility whose ``total_spaces`` is null is untracked —
not a data gap, see ``ParkingFacility.total_spaces`` — and gets
"Availability not tracked" instead of a number. A ``total_spaces`` of 0 is
treated the same way: there is no meaningful "N of 0 free", and Group A's
``step_occupancy`` never moves a zero-capacity facility either.
"""

NOT_TRACKED_TEXT = "Availability not tracked"

# Fullness levels, least full first: (level key, label, upper bound on
# percent full, exclusive). The plan gives no thresholds; these follow the
# same three-step "empty / moderate / full" vocabulary the ranking's
# availability bonus uses (design reference), worded for parking.
LEVELS = [
    ("plenty", "Plenty of space", 60),
    ("filling", "Filling up", 90),
    ("nearly_full", "Nearly full", None),
]
FULL_LABEL = "Full"


def parking_availability(total_spaces, occupied_spaces) -> dict:
    """What the map shows for one facility's space count.

    Returns ``{"tracked": False, "text": "Availability not tracked"}`` when
    ``total_spaces`` is null or 0. Otherwise returns ``tracked`` (True),
    ``simulated`` (always True — the only source is Group A's simulation),
    ``free``, ``total``, ``percent_full`` (0-100, rounded down), ``level`` (a key
    from ``LEVELS``), ``level_label`` and ``text`` ("N of T spaces free").

    ``full`` is True when no space is free (the label is then "Full" although ``level`` stays
    ``nearly_full``); the "Not full" filter hides exactly those lots (``crowd.parking_is_full``).

    ``occupied_spaces`` is clamped to ``[0, total_spaces]``: an admin can
    lower ``total_spaces`` below the current occupancy before the next
    simulation step clamps it, and the map should never say "-3 free".
    """
    if not total_spaces:
        return {"tracked": False, "text": NOT_TRACKED_TEXT}
    occupied = max(0, min(total_spaces, occupied_spaces or 0))
    free = total_spaces - occupied
    # Rounded down, so "100% full" only ever appears with no space free.
    percent_full = occupied * 100 // total_spaces
    level, label = next(
        (key, text) for key, text, upper in LEVELS if upper is None or percent_full < upper
    )
    if free == 0:
        label = FULL_LABEL
    return {
        "tracked": True,
        "simulated": True,
        "free": free,
        "total": total_spaces,
        "percent_full": percent_full,
        "level": level,
        "level_label": label,
        "full": free == 0,
        "text": f"{free} of {total_spaces} spaces free",
    }

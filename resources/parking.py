"""Simulated parking occupancy (Phase 8 Task 1, Group A).

No real-time parking feed exists for UNC Charlotte, and the plan deliberately
avoids needing one: this module nudges each *tracked* ``ParkingFacility``'s
``occupied_spaces`` toward a time-of-day target instead, so demo numbers rise
through class hours and fall in the evening. Every value this produces is
simulated, never real — ``ParkingFacility``'s own docstring and every view
that displays occupancy say so.

``step_all_facilities`` is meant to run on a schedule in production (see the
``step_parking_occupancy`` management command and its Render cron job); each
call moves occupancy part of the way toward a freshly-jittered target rather
than jumping straight to it, so repeated runs settle near the curve instead
of snapping to it — a facility ten minutes from now looks like it changed
some, not like it teleported to a different day's number.

A facility with ``total_spaces`` null is untracked (not a data gap — see
``ParkingFacility.total_spaces``'s own docstring) and is never touched here.
"""

import random

from django.utils import timezone

# (hour, target occupancy fraction) control points, hour in 0-24, wrapping at
# midnight. Linearly interpolated between consecutive points by
# target_occupancy_fraction(). Deliberately not weekend-aware — the plan
# doesn't ask for that, and a flat Mon-Sun curve is the simplest thing that
# satisfies "numbers rise through class hours and fall in the evening."
CURVE_POINTS = [
    (0, 0.05),
    (6, 0.05),
    (7, 0.20),
    (9, 0.75),
    (12, 0.90),
    (14, 0.90),
    (17, 0.55),
    (19, 0.25),
    (21, 0.10),
    (24, 0.05),
]

# How far the jittered target can land above/below the curve's own value,
# and how much of the remaining gap one step closes — small enough that no
# single run jumps a facility from near-empty to near-full.
JITTER = 0.05
STEP_FRACTION = 0.3


def target_occupancy_fraction(hour: float) -> float:
    """The curve's target occupancy (0.0-1.0) at ``hour`` (0-24, fractional
    minutes allowed), linearly interpolated between ``CURVE_POINTS``.
    """
    hour = hour % 24
    # strict=False: CURVE_POINTS[1:] is intentionally one element shorter,
    # pairing each point with its successor.
    for (h1, f1), (h2, f2) in zip(CURVE_POINTS, CURVE_POINTS[1:], strict=False):
        if h1 <= hour <= h2:
            span = h2 - h1
            if span == 0:
                return f1
            t = (hour - h1) / span
            return f1 + (f2 - f1) * t
    return CURVE_POINTS[-1][1]


def step_occupancy(current: int, total: int, *, hour: float, rng=random) -> int:
    """One tick of a single facility's ``occupied_spaces`` toward a
    jittered time-of-day target, clamped to ``[0, total]``. ``rng`` takes
    anything with a ``.uniform(a, b)`` method — the module itself by
    default, or a seeded ``random.Random()`` for a deterministic test.
    """
    if total <= 0:
        return 0
    target_fraction = target_occupancy_fraction(hour) + rng.uniform(-JITTER, JITTER)
    target_fraction = max(0.0, min(1.0, target_fraction))
    target = target_fraction * total
    new_value = current + (target - current) * STEP_FRACTION
    return max(0, min(total, round(new_value)))


def step_all_facilities(now=None) -> int:
    """Steps every tracked ``ParkingFacility`` one tick. Returns how many
    rows actually changed (rounding can mean a step produces the same
    integer it started from, especially near a clamp).
    """
    from resources.models import ParkingFacility

    now = now or timezone.localtime()
    hour = now.hour + now.minute / 60
    changed = 0
    for facility in ParkingFacility.objects.filter(total_spaces__isnull=False):
        new_value = step_occupancy(facility.occupied_spaces, facility.total_spaces, hour=hour)
        if new_value != facility.occupied_spaces:
            facility.occupied_spaces = new_value
            facility.save(update_fields=["occupied_spaces"])
            changed += 1
    return changed

"""Near Me ranking (Phase 4; Group A owns it, per the master plan's task groups).

Scores every resource against a starting point and returns them best first:

    score = (4 - rank_tier) * 10
            - walk_minutes * 1.5
            + availability_bonus
            - closed_penalty

The tier term lets a higher-priority category (rest before food before study)
win at equal distance; the walk term lets a close resource beat a far one of a
better tier. See the "Near me ranking" section of
docs/pipeline/shared/mockups/design-reference.html for the worked example.

Only resources are ranked. Buildings never appear in the results; they are
places that hold resources, not answers themselves.
"""

import datetime
from dataclasses import dataclass

from django.utils import timezone

from .access import access_now, access_snapshot, inside_typical_hours
from .crowd import is_full
from .models import Resource
from .tips import latest_signals
from .utils import distance_miles

# --- Weights ----------------------------------------------------------------
# Every tunable number lives here so retuning never means hunting through logic.

TIER_CEILING = 4  # (TIER_CEILING - rank_tier): tier 1 -> 3, tier 3 -> 1
TIER_WEIGHT = 10
WALK_MINUTE_WEIGHT = 1.5
WALKING_SPEED_MPH = 2.5  # owner decision, 2026-09-29

# From the most recent tip's availability_signal. No recent tip scores 0.
AVAILABILITY_BONUS = {"empty": 5, "moderate": 0, "full": -8}

# Subtracted when the current time falls outside a resource's typical hours.
# The plan doesn't fix a value; 20 is large enough that an open resource
# almost always outranks a closed one, but a closed tier-1 spot next door can
# still beat an open tier-3 spot across campus.
CLOSED_PENALTY = 20

# Phase 14 task 10: a small bump when a friend is registered for an upcoming
# (or in-progress) club-less session at this resource's building.
FRIEND_REGISTERED_BONUS = 3

# A resource with no category (or only untiered ones) ranks as the lowest tier.
DEFAULT_TIER = 3


@dataclass(frozen=True)
class RankedResource:
    """One Near Me result plus the inputs that produced its score."""

    resource: Resource
    score: float
    tier: int
    distance_miles: float
    walk_minutes: float
    availability: str | None
    # True when the closed penalty was applied (the building is restricted, or
    # the resource's own typical hours say closed), not just "closed hours".
    is_closed: bool
    # The building's door access now ("open" / "id_required" / "restricted"),
    # None for a standalone resource or a building with no published access.
    access_level: str | None = None
    access_changes_soon: bool = False


def walk_minutes(miles: float) -> float:
    """Straight-line walking time for a distance at WALKING_SPEED_MPH."""
    return miles / WALKING_SPEED_MPH * 60


def best_tier(resource: Resource) -> int:
    """The resource's best (lowest) rank_tier across all its categories."""
    tiers = [c.rank_tier for c in resource.categories.all() if c.rank_tier is not None]
    return min(tiers) if tiers else DEFAULT_TIER


def is_closed(resource: Resource, now: datetime.time) -> bool:
    """True when ``now`` falls outside the resource's typical hours.

    Resources without both times set are never treated as closed. A close time
    earlier than the open time means the hours run past midnight, and equal
    times (00:00-00:00, say) mean open around the clock.
    """
    opens, closes = resource.typical_open_time, resource.typical_close_time
    if opens is None or closes is None:
        return False
    return not inside_typical_hours(opens, closes, now)


def score(
    tier: int,
    minutes: float,
    availability: str | None = None,
    closed: bool = False,
    friend_registered: bool = False,
) -> float:
    """The ranking formula on its own, independent of the database."""
    total = (TIER_CEILING - tier) * TIER_WEIGHT - minutes * WALK_MINUTE_WEIGHT
    total += AVAILABILITY_BONUS.get(availability, 0)
    if closed:
        total -= CLOSED_PENALTY
    if friend_registered:
        total += FRIEND_REGISTERED_BONUS
    return total


def _friend_session_building_ids(viewer, now):
    """Building ids where a friend of ``viewer`` is registered for an
    active club-less session that has not ended. One query. Empty when
    the viewer is anonymous or has no friends.
    """
    if viewer is None or not getattr(viewer, "is_authenticated", False):
        return set()
    from resources.friends import friend_ids_of
    from resources.models import Event, EventRegistration

    friend_ids = list(friend_ids_of(viewer))
    if not friend_ids:
        return set()
    return set(
        EventRegistration.objects.filter(
            user_id__in=friend_ids,
            status=EventRegistration.Status.REGISTERED,
            event__club__isnull=True,
            event__status=Event.Status.ACTIVE,
            event__end_time__gt=now,
            event__building_id__isnull=False,
        ).values_list("event__building_id", flat=True)
    )


def rank_resources(
    lat, lng, *, resources=None, now=None, limit=None, viewer=None, hide_full=False
) -> list[RankedResource]:
    """Rank resources from a starting point, highest score first.

    ``resources`` defaults to every resource; pass a queryset to rank a subset
    (one category, say). ``now`` is a timezone-aware datetime and defaults to
    the current campus time. Ties go to the nearer resource, then by name.

    A resource inside a building is penalised as closed when the building's
    door access (``access.access_now``) is ``restricted`` OR its own typical
    hours say closed. ``id_required`` and unknown access never penalise, and a
    standalone resource only has its own hours. Access for every candidate
    building comes from one ``access_snapshot`` (two queries in total).

    Availability comes from ``tips.latest_signals`` — one bulk query for
    every resource being ranked, not one ``Tip`` query per resource — and
    only counts an active, unexpired availability tip (``Tip.expires_at``
    vs. "now"); a resolved or expired tip scores neutral, same as no tip
    at all.

    ``viewer`` is optional. When signed in, a resource whose building has
    a friend registered for an upcoming study session gets
    ``FRIEND_REGISTERED_BONUS`` (Phase 14 task 10). Anonymous ranking is
    unchanged and does no friendship queries.

    ``hide_full`` (the "Not full" filter, Phase 20d) leaves out a resource whose live availability
    signal, the very one scored here, says full. A resource with no live signal stays.
    """
    if resources is None:
        resources = Resource.objects.all()
    now = timezone.localtime(now) if now else timezone.localtime()
    current_time = now.time()

    resource_list = list(resources.select_related("building").prefetch_related("categories"))
    signals = latest_signals([r.id for r in resource_list], now=now)
    building_ids = {r.building_id for r in resource_list if r.building_id is not None}
    snapshot = access_snapshot(now, building_ids)
    friend_buildings = _friend_session_building_ids(viewer, now)
    access_by_building = {}

    ranked = []
    for resource in resource_list:
        if hide_full and is_full(signals.get(resource.id, (None, None))[0]):
            continue
        miles = distance_miles(lat, lng, resource.latitude, resource.longitude)
        minutes = walk_minutes(miles)
        tier = best_tier(resource)
        signal, _reported_at = signals.get(resource.id, (None, None))
        closed = is_closed(resource, current_time)
        access_level, changes_soon = None, False
        if resource.building is not None:
            if resource.building_id not in access_by_building:
                access_by_building[resource.building_id] = access_now(
                    resource.building, now, snapshot=snapshot
                )
            status = access_by_building[resource.building_id]
            access_level, changes_soon = status.level, status.changes_soon
            closed = closed or status.level == "restricted"
        ranked.append(
            RankedResource(
                resource=resource,
                score=score(
                    tier,
                    minutes,
                    signal,
                    closed,
                    friend_registered=resource.building_id in friend_buildings,
                ),
                tier=tier,
                distance_miles=miles,
                walk_minutes=minutes,
                availability=signal,
                is_closed=closed,
                access_level=access_level,
                access_changes_soon=changes_soon,
            )
        )

    ranked.sort(key=lambda r: (-r.score, r.distance_miles, r.resource.name))
    return ranked[:limit] if limit else ranked

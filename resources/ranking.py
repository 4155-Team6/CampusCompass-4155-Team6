"""Near Me ranking (Phase 4, Group B).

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

from django.db.models import Prefetch
from django.utils import timezone

from .models import Resource, Tip
from .utils import distance_miles

# --- Weights ----------------------------------------------------------------
# Every tunable number lives here so retuning never means hunting through logic.

TIER_CEILING = 4  # (TIER_CEILING - rank_tier): tier 1 -> 3, tier 3 -> 1
TIER_WEIGHT = 10
WALK_MINUTE_WEIGHT = 1.5
WALKING_SPEED_MPH = 2.5  # owner decision, 2026-09-29

# From the most recent tip's availability_signal. No recent tip scores 0.
AVAILABILITY_BONUS = {"empty": 5, "moderate": 0, "full": -8}

# How long a tip counts as "recent" (owner decision, 2026-10-05). Only a tip
# from this window moves the availability bonus, and Group B's pages use the
# same window wherever they show a resource's latest tip.
RECENT_TIP_WINDOW = datetime.timedelta(hours=2)

# Subtracted when the current time falls outside a resource's typical hours.
# The plan doesn't fix a value; 20 is large enough that an open resource
# almost always outranks a closed one, but a closed tier-1 spot next door can
# still beat an open tier-3 spot across campus.
CLOSED_PENALTY = 20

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
    is_closed: bool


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
    if opens is None or closes is None or opens == closes:
        return False
    if opens < closes:
        return not (opens <= now < closes)
    return closes <= now < opens


def recent_tip_cutoff(now=None) -> datetime.datetime:
    """The oldest ``created_at`` a tip may have and still count as recent."""
    return (now or timezone.now()) - RECENT_TIP_WINDOW


def recent_tips(now=None):
    """Tips inside RECENT_TIP_WINDOW, newest first (Tip.Meta.ordering)."""
    return Tip.objects.filter(created_at__gte=recent_tip_cutoff(now))


def latest_availability(resource: Resource, now=None) -> str | None:
    """The availability_signal of this resource's most recent tip, or None
    when it has no tip from the last RECENT_TIP_WINDOW, which scores as
    neutral.

    Tip.Meta.ordering is already ``-created_at``, so the first cached row is
    the latest report. ``list(...all())`` uses the prefetch cache when
    ``rank_resources`` has loaded ``tip_set`` (already narrowed to recent
    tips there); ``.first()`` would issue a new query per resource and break
    the ranking query-count test. The age check here keeps the answer the
    same when the caller didn't prefetch.
    """
    tips = list(resource.tip_set.all())
    if not tips or tips[0].created_at < recent_tip_cutoff(now):
        return None
    return tips[0].availability_signal


def score(
    tier: int, minutes: float, availability: str | None = None, closed: bool = False
) -> float:
    """The ranking formula on its own, independent of the database."""
    total = (TIER_CEILING - tier) * TIER_WEIGHT - minutes * WALK_MINUTE_WEIGHT
    total += AVAILABILITY_BONUS.get(availability, 0)
    if closed:
        total -= CLOSED_PENALTY
    return total


def rank_resources(lat, lng, *, resources=None, now=None, limit=None) -> list[RankedResource]:
    """Rank resources from a starting point, highest score first.

    ``resources`` defaults to every resource; pass a queryset to rank a subset
    (one category, say). ``now`` is a timezone-aware datetime and defaults to
    the current campus time. Ties go to the nearer resource, then by name.
    Only tips from the last RECENT_TIP_WINDOW before ``now`` are loaded (one
    prefetch query), so older tips never move a score.
    """
    if resources is None:
        resources = Resource.objects.all()
    now = timezone.localtime(now) if now else timezone.localtime()
    current_time = now.time()

    recent = Prefetch("tip_set", queryset=recent_tips(now))
    ranked = []
    for resource in resources.select_related("building").prefetch_related("categories", recent):
        miles = distance_miles(lat, lng, resource.latitude, resource.longitude)
        minutes = walk_minutes(miles)
        tier = best_tier(resource)
        availability = latest_availability(resource, now)
        closed = is_closed(resource, current_time)
        ranked.append(
            RankedResource(
                resource=resource,
                score=score(tier, minutes, availability, closed),
                tier=tier,
                distance_miles=miles,
                walk_minutes=minutes,
                availability=availability,
                is_closed=closed,
            )
        )

    ranked.sort(key=lambda r: (-r.score, r.distance_miles, r.resource.name))
    return ranked[:limit] if limit else ranked

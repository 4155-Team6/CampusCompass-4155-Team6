"""Club discovery queries (Phase 18, Group A).

Read-only helpers the Clubs home builds on. No request, no template and no
sign-in: what a signed-out visitor may see is the whole point of this module.
"""

from datetime import timedelta
from typing import NamedTuple

from django.utils import timezone

from resources.events import visible_events_for
from resources.models import Club, Event

FEATURED_WINDOW_DAYS = 7
FEATURED_CLUBS_LIMIT = 8


class FeaturedClub(NamedTuple):
    """One entry of the "Featured this week" carousel."""

    club: Club
    event: Event  # that club's soonest qualifying event


def featured_clubs(now=None) -> list[FeaturedClub]:
    """Clubs to feature at ``now`` (default: the current time).

    Approved clubs with an active event starting from ``now`` up to
    ``FEATURED_WINDOW_DAYS`` days ahead (both ends inclusive), each paired with
    its soonest such event, soonest first (ties by club name), at most
    ``FEATURED_CLUBS_LIMIT``. Needs no sign-in: only what a signed-out visitor
    can see counts, so members-only events never feature a club and a club-less
    study session is never a "club".

    An event that has already started, or is cancelled or archived, does not
    count. One query; it stops reading once it has enough clubs.
    """
    now = now or timezone.now()
    upcoming = (
        visible_events_for(None)  # approved clubs, non-members-only events
        .select_related("resource")  # the carousel card names the place; same query
        .filter(
            club__isnull=False,
            status=Event.Status.ACTIVE,
            start_time__gte=now,
            start_time__lte=now + timedelta(days=FEATURED_WINDOW_DAYS),
        )
        .order_by("start_time", "club__name", "id")
    )
    featured: list[FeaturedClub] = []
    seen_clubs: set[int] = set()
    for event in upcoming.iterator():
        if event.club_id in seen_clubs:
            continue  # this club's soonest event was already taken
        seen_clubs.add(event.club_id)
        featured.append(FeaturedClub(club=event.club, event=event))
        if len(featured) == FEATURED_CLUBS_LIMIT:
            break
    return featured

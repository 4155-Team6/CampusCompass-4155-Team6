"""Read-side helpers for the Notifications page rail (Phase 19f C, Group B).

Group A's ``notifications.updates_for`` is still the only query the page is
built on (it already keeps tips out of Updates), and Group A's
``NotificationState.notifications_seen_at`` is still the only read state. This
module only sorts Updates into the rail's kinds, counts the unread ones per
kind, and lists active tips on the student's saved places. It never writes.

Tips never count toward the bell (P19 decision; ``notifications.py``): the
Tips rail entry is counted here from ``Tip`` rows, separately, and nothing in
this module touches ``unread_updates_count``.

The kind mapping (plan J-15) comes from every ``notify(`` call site on this
branch (``events.py``, ``clubs.py``, ``announcements.py``, ``friends.py``) plus
the seed's notification types (``seed_demo_data.py``). Friend requests sit
under Study groups, where 19b puts Friends. Any other type (the seed's
"report", say) is listed under All only.
"""

from django.db.models import Count, Q

from .favorites import favorite_ids
from .models import Favorite, Tip
from .notifications import updates_for

NOTIFICATION_KINDS = {
    "events": {
        "types": frozenset({"waitlist", "event_removed", "event_cancelled"}),
        "label": "Events",
        "link_label": "View event",
        "tone": "quiet",
    },
    "clubs": {
        "types": frozenset({"club", "club_removed", "club_approved", "president_nominated"}),
        "label": "Clubs",
        "link_label": "View club",
        "tone": "acc",
    },
    "study": {
        "types": frozenset({"session_reminder", "session_invite", "friend"}),
        "label": "Study groups",
        "link_label": "Open",
        "tone": "rest",
    },
}
DEFAULT_LINK_LABEL = "Open"
DEFAULT_TONE = "mute"
RAIL_KINDS = ("all", "events", "clubs", "study", "tips")


def kind_of(notification_type) -> str | None:
    """The rail kind for a notification type, matched case-insensitively and
    ignoring surrounding spaces, or None for a type shown under All only."""
    normalized = str(notification_type or "").strip().lower()
    for kind, spec in NOTIFICATION_KINDS.items():
        if normalized in spec["types"]:
            return kind
    return None


def filter_kind(updates, kind):
    """``updates`` narrowed to one rail kind (``events``, ``clubs`` or
    ``study``); any other kind returns ``updates`` unchanged. Case-insensitive,
    like ``updates_for``'s own tip exclusion."""
    spec = NOTIFICATION_KINDS.get(kind)
    if spec is None:
        return updates
    condition = Q()
    for notification_type in sorted(spec["types"]):
        condition |= Q(type__iexact=notification_type)
    return updates.filter(condition)


def unread_counts(user, cutoff) -> dict:
    """``{"all": n, "events": n, "clubs": n, "study": n}``: the user's Updates
    newer than ``cutoff`` (every Update when ``cutoff`` is None, which reads
    as "never opened the bell"). One grouped query."""
    updates = updates_for(user)
    if cutoff is not None:
        updates = updates.filter(created_at__gt=cutoff)
    counts = {"all": 0, **{kind: 0 for kind in NOTIFICATION_KINDS}}
    for row in updates.order_by().values("type").annotate(n=Count("id")):
        counts["all"] += row["n"]
        kind = kind_of(row["type"])
        if kind:
            counts[kind] += row["n"]
    return counts


def saved_place_tips(user, *, now):
    """Active tips (``Tip.objects.active``) on the buildings and resources
    ``user`` has saved, newest first, with their place loaded. Tips are
    anonymous: callers must never show ``tip.user``."""
    ids = favorite_ids(user)
    resource_ids = ids.get(Favorite.TargetType.RESOURCE, set())
    building_ids = ids.get(Favorite.TargetType.BUILDING, set())
    if not resource_ids and not building_ids:
        return Tip.objects.none()
    return (
        Tip.objects.active(now=now)
        .filter(Q(resource_id__in=resource_ids) | Q(building_id__in=building_ids))
        .select_related("resource", "building")
        .order_by("-created_at", "-id")
    )


def has_saved_places(user) -> bool:
    """True when the user has saved any building or resource (the places tips
    can be about)."""
    return Favorite.objects.filter(
        user=user,
        target_type__in=[Favorite.TargetType.BUILDING, Favorite.TargetType.RESOURCE],
    ).exists()

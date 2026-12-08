"""Create and read in-app Notification rows.

Group A's model stores the rows; succession (and later events) write through
``notify`` so callers never construct Notification by hand.

"Updates" (the bell) is every Notification except tip-typed ones, read through
``updates_for`` and counted through ``unread_updates_count``. Tips are their
own feed (``resources.tips.tips_feed``) and never mix with Updates.
"""

from resources.demo_accounts import is_demo_account
from resources.models import Notification, NotificationState

# Types that belong to the tips feed, never to Updates. A Tip is a row in
# resources.Tip, not a Notification; "tip" survives only as legacy/seed rows.
TIP_NOTIFICATION_TYPES = frozenset({"tip"})

TIP_NOTIFICATION_REFUSED = (
    "Tips are not notifications: they are read from the tips feed "
    "(resources.tips.tips_feed), so a Notification of type 'tip' would never be shown."
)


def safe_notification_link(url):
    """Only a same-site path is ever rendered as a link, never a ``javascript:`` URI and never a
    scheme-relative ``//host`` (which browsers resolve to a different origin, the same risk as an
    absolute URL to somewhere else). Anything else is the empty string."""
    return url if url.startswith("/") and not url.startswith("//") else ""


def notify(*, user, type, message, link_url=""):
    """Append one newest-first notification for ``user``. A demo account gets none (returns None).

    Raises ValueError for a type in TIP_NOTIFICATION_TYPES, so a future
    caller cannot silently write a row that no list will ever show.
    """
    # Types are free text, so "Tip" or " tip" must not slip past the guard.
    # Stored types are written as given by notify(); updates_for matches
    # case-insensitively as a second line of defence for rows written elsewhere.
    if str(type).strip().lower() in TIP_NOTIFICATION_TYPES:
        raise ValueError(TIP_NOTIFICATION_REFUSED)
    if is_demo_account(user):
        return None
    return Notification.objects.create(
        user=user,
        type=type,
        message=message,
        link_url=link_url or "",
    )


def updates_for(user):
    """The user's Updates, newest first: every Notification whose type is not
    in TIP_NOTIFICATION_TYPES. Ordered (-created_at, -id) like the bell page.
    An anonymous user has none.

    This is the one query every Updates surface should be built on, so a tip
    cannot reach the list by filtering in a template instead.
    """
    if not getattr(user, "is_authenticated", False):
        return Notification.objects.none()
    updates = Notification.objects.filter(user=user)
    for tip_type in TIP_NOTIFICATION_TYPES:
        # iexact: "Tip"/"TIP" rows are tips too. Trimming cannot be done in the
        # ORM filter; notify() refuses a padded " tip" at write time.
        updates = updates.exclude(type__iexact=tip_type)
    return updates.order_by("-created_at", "-id")


def unread_updates_count(user) -> int:
    """Updates newer than ``NotificationState.notifications_seen_at`` (all of
    them when the user has no state row, which reads as "never opened the
    bell"). Anonymous users get 0. Read-only: it never writes the state.
    """
    if not getattr(user, "is_authenticated", False):
        return 0
    seen_at = (
        NotificationState.objects.filter(user=user)
        .values_list("notifications_seen_at", flat=True)
        .first()
    )
    updates = updates_for(user)
    if seen_at:
        updates = updates.filter(created_at__gt=seen_at)
    return updates.count()


# ---------------------------------------------------------------------------
# The Updates page's filters (Phase 19f). Notification.type is free text, so each
# filter is a set of the types the app actually writes (resources/events.py, clubs.py,
# announcements.py, friends.py, and the demo seed). A type in none of them (a report
# resolving) shows under All only. Tips are not here: they are their own list.
# ---------------------------------------------------------------------------

EVENT_TYPES = frozenset({"waitlist", "event_removed", "event_cancelled"})
CLUB_TYPES = frozenset(
    {
        "club",
        "club_removed",
        "club_approved",
        "president_nominated",
        "club_invite",
        "club_invite_answer",
        "club_leader_suspended",
        "club_leader_restored",
    }
)
STUDY_TYPES = frozenset({"session_reminder", "session_invite", "friend"})
CATEGORY_TYPES = {"events": EVENT_TYPES, "clubs": CLUB_TYPES, "study": STUDY_TYPES}
CATEGORIES = ("events", "clubs", "study")


def category_of(notification_type):
    """ "events", "clubs" or "study" for a notification type, or "" when it is in none of them.
    Case and padding are ignored, like updates_for's tip check."""
    key = str(notification_type).strip().lower()
    for category, types in CATEGORY_TYPES.items():
        if key in types:
            return category
    return ""


def update_counts(user, seen_at):
    """``{"all": (total, new), "events": ..., "clubs": ..., "study": ...}`` for ``user``'s Updates
    (never tips), where ``new`` is "arrived after ``seen_at``" (all of them when it is None). One
    grouped query however many Updates there are."""
    from django.db.models import Count, Q

    new_filter = Q(created_at__gt=seen_at) if seen_at else Q()
    rows = (
        updates_for(user)
        .order_by()
        .values("type")
        .annotate(total=Count("id"), new=Count("id", filter=new_filter))
    )
    counts = {key: [0, 0] for key in ("all", *CATEGORIES)}
    for row in rows:
        for key in ("all", category_of(row["type"])):
            if key:
                counts[key][0] += row["total"]
                counts[key][1] += row["new"]
    return {key: tuple(value) for key, value in counts.items()}


def raw_types_for(user, category):
    """The stored ``type`` values of ``user``'s Updates that belong to ``category`` (so a filter
    can use ``type__in`` and still match "Waitlist" or " waitlist" written elsewhere)."""
    types = updates_for(user).order_by().values_list("type", flat=True).distinct()
    return [t for t in types if category_of(t) == category]

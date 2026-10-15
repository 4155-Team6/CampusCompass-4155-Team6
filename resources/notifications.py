"""Create and read in-app Notification rows.

Group A's model stores the rows; succession (and later events) write through
``notify`` so callers never construct Notification by hand.

"Updates" (the bell) is every Notification except tip-typed ones, read through
``updates_for`` and counted through ``unread_updates_count``. Tips are their
own feed (``resources.tips.tips_feed``) and never mix with Updates.
"""

from resources.models import Notification, NotificationState

# Types that belong to the tips feed, never to Updates. A Tip is a row in
# resources.Tip, not a Notification; "tip" survives only as legacy/seed rows.
TIP_NOTIFICATION_TYPES = frozenset({"tip"})

TIP_NOTIFICATION_REFUSED = (
    "Tips are not notifications: they are read from the tips feed "
    "(resources.tips.tips_feed), so a Notification of type 'tip' would never be shown."
)


def notify(*, user, type, message, link_url=""):
    """Append one newest-first notification for ``user``.

    Raises ValueError for a type in TIP_NOTIFICATION_TYPES, so a future
    caller cannot silently write a row that no list will ever show.
    """
    # Types are free text, so "Tip" or " tip" must not slip past the guard.
    # Stored types are written as given by notify(); updates_for matches
    # case-insensitively as a second line of defence for rows written elsewhere.
    if str(type).strip().lower() in TIP_NOTIFICATION_TYPES:
        raise ValueError(TIP_NOTIFICATION_REFUSED)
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

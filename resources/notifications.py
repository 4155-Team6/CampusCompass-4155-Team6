"""Create in-app Notification rows.

Group A's model stores the rows; succession (and later events) write through
this helper so callers never construct Notification by hand.
"""

from resources.models import Notification


def notify(*, user, type, message, link_url=""):
    """Append one newest-first notification for ``user``."""
    return Notification.objects.create(
        user=user,
        type=type,
        message=message,
        link_url=link_url or "",
    )

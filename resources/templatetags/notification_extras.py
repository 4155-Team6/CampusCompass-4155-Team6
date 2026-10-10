"""Template filter for the notification bell's unread badge
(feature/notification-badge).

Read-only on purpose: the bell renders on every page (templates/base.html),
so this must never write. The one place the "seen" state actually changes
is resources.student_views.notifications_view, when a student opens the
bell page — that's the only write, and it only happens there.
"""

from django import template

from resources.models import Notification, NotificationState

register = template.Library()


@register.filter
def unread_notification_count(user):
    """How many of ``user``'s notifications arrived after they last opened
    the bell page. No ``NotificationState`` row yet reads as "never
    opened it" — every notification counts as unread, same as a student
    who has never visited /notifications/.
    """
    if not getattr(user, "is_authenticated", False):
        return 0
    seen_at = (
        NotificationState.objects.filter(user=user)
        .values_list("notifications_seen_at", flat=True)
        .first()
    )
    notifications = Notification.objects.filter(user=user)
    if seen_at:
        notifications = notifications.filter(created_at__gt=seen_at)
    return notifications.count()

"""Template filter for the notification bell's unread badge
(feature/notification-badge).

Read-only on purpose: the bell renders on every page (templates/base.html),
so this must never write. The one place the "seen" state actually changes
is resources.student_views.notifications_view, when a student opens the
bell page — that's the only write, and it only happens there.
"""

from django import template

from resources.notifications import unread_updates_count

register = template.Library()


@register.filter
def unread_notification_count(user):
    """How many of ``user``'s Updates arrived after they last opened the bell
    page (``notifications.unread_updates_count``). Tips never count: they have
    their own feed (Phase 11 task 7). No ``NotificationState`` row yet reads as
    "never opened it", so every Update counts as unread.
    """
    return unread_updates_count(user)


@register.simple_tag(takes_context=True)
def unconfirmed_email(context):
    """The address a signed-in student has not confirmed yet ("" when it is confirmed, or for a
    visitor), for the banner under the top bar. Read from the session (``accounts.banner_address``),
    so it adds no query to a page."""
    from resources.accounts import banner_address

    request = context.get("request")
    return banner_address(request) if request is not None else ""

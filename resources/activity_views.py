"""One event's activity page (task 13): who joined, left or joined the waitlist, newest first, for a
host or an officer who may manage the event. Opening it marks that group read for the viewer, the one
place group read state changes besides "Mark all as read"."""

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_safe

from . import activity
from .events import user_can_manage_event, visible_events_for


@login_required
@require_safe
def activity_group(request, event_id):
    """The activity page for one event (403 unless the viewer may manage it). Which rows were new is
    worked out before the visit marks the group read, so they are still highlighted."""
    event = get_object_or_404(
        visible_events_for(request.user).select_related("club", "building"), pk=event_id
    )
    if not user_can_manage_event(request.user, event):
        raise PermissionDenied
    page, rows = activity.detail_page(request.user, event, request.GET.get("page"))
    activity.mark_read(request.user, event)
    return render(
        request,
        "resources/activity_group.html",
        {"event": event, "page": page, "rows": rows, "window_days": activity.WINDOW_DAYS},
    )

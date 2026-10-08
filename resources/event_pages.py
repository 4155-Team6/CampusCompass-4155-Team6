"""Event pages for students and club officers (Phase 7, Group B).

Phase 7A holds only the event form shell, ``event_create``. Group A's
``Event`` model and event functions don't exist yet, so the form is laid
out in full but can't be sent: no ``<form method="post">``, a disabled
submit, and GET/HEAD only. Who may open it is decided for real by Group
D's ``user_can_post_events``, which is the Phase 6 criterion "a member
without ``can_post_events`` cannot reach the event creation form".

Later phases add the Events tab list, event detail, register/unregister and
officer actions here, each calling Group A's functions
(docs/pipeline/group-b/10-phase7-plan.md §3.1 and §3.3). Every student-facing
event query will start from Group A's ``Event.objects.visible_to(user)``.
"""

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_safe

from .clubs import user_can_post_events
from .event_forms import EventForm
from .models import Club


@require_safe
@login_required
def event_create(request, club_id):
    """The "Post an event" form for ``club_id`` (Phase 7A shell).

    Anonymous -> sign-in with ``next``; a club that isn't approved -> 404
    (``Club.objects.visible()``); a viewer without Group D's
    ``user_can_post_events`` -> 403. Anything but GET/HEAD -> 405 until
    Group A's ``create_event`` (A-E8) exists and Phase 7D wires the submit.
    """
    club = get_object_or_404(Club.objects.visible(), pk=club_id)
    if not user_can_post_events(request.user, club):
        raise PermissionDenied
    return render(
        request,
        "resources/event_form.html",
        {"club": club, "form": EventForm(club=club)},
    )

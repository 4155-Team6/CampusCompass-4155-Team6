"""The "Add to calendar" download (Phase 11 task 6, Group A).

Group A owns this endpoint because the response format is the feature;
Group B's templates only link to ``event_ics``.
"""

from django.contrib.auth.views import redirect_to_login
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils.text import slugify
from django.views.decorators.http import require_safe

from . import calendar_feed
from .calendar_links import event_ics
from .events import visible_events_for

DEFAULT_FILENAME = "campus-compass-event"
MAX_FILENAME_SLUG_CHARS = 60


@require_safe
def event_ics_download(request, pk):
    """Serve one event as an ``.ics`` attachment.

    Visibility is exactly ``visible_events_for`` (a hidden event is a 404, the
    same as ``event_detail``, so existence does not leak). A club-less study
    session needs sign-in, mirroring the study-session share link; club
    events stay downloadable anonymously. Cancelled and past events are still
    served: the file says ``STATUS:CANCELLED``, and whether to show the
    button is the template's call.
    """
    event = get_object_or_404(visible_events_for(request.user), pk=pk)
    if event.club_id is None and not request.user.is_authenticated:
        return redirect_to_login(request.get_full_path())
    event_url = request.build_absolute_uri(reverse("event_detail", args=[event.pk]))
    slug = slugify(event.title)[:MAX_FILENAME_SLUG_CHARS].strip("-") or DEFAULT_FILENAME
    response = HttpResponse(
        event_ics(event, event_url=event_url), content_type="text/calendar; charset=utf-8"
    )
    response["Content-Disposition"] = f'attachment; filename="{slug}.ics"'
    return response


@require_safe
def calendar_feed_download(request, token):
    """The subscription feed. No sign-in: a calendar app cannot do one, so the token in the address
    is the credential. An unknown or replaced token is a plain 404 that says nothing about which. The
    address is never passed on in a Referer header or indexed."""
    user = calendar_feed.user_for_token(token)
    if user is None:
        raise Http404("No such calendar.")
    response = HttpResponse(
        calendar_feed.feed_ics(user, request=request),
        content_type="text/calendar; charset=utf-8",
    )
    response["Cache-Control"] = "private, max-age=300"
    response["Referrer-Policy"] = "no-referrer"
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response

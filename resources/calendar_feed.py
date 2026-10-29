"""The calendar subscription feed (docs/redesign/Email-Settings-Calendar.dc.html).

A student subscribes once to ``/cal/<token>.ics`` in Google, Apple or Outlook Calendar and their
events stay up to date. The address is the credential (calendar apps cannot sign in), so the token
is long and random, and "Make a new link" replaces it.

The feed holds the events the student is registered for or hosts. A cancelled event stays in it
with ``STATUS:CANCELLED`` (and a higher SEQUENCE) so the calendar app marks or removes the entry
rather than keeping a stale one; one the student left simply drops out. Times are written in
America/New_York with a VTIMEZONE block, the way the events are shown in the app. UIDs are the same
``event-<pk>@campus-compass`` the one-event download uses, so the two never duplicate each other.
"""

import datetime
import secrets
from urllib.parse import quote
from zoneinfo import ZoneInfo

from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from . import bans
from .accounts import profile_for
from .calendar_links import PRODID, fold_lines, vevent_lines
from .events import visible_events_for
from .models import Event, EventRegistration, ProfileDetails

TIMEZONE_NAME = "America/New_York"
CALENDAR_NAME = "Campus Compass"
# Events that ended longer ago than this are left out, so the file stays small. Calendar apps keep
# the entries they already have.
KEEP_PAST_DAYS = 30
# Hosting a cancelled event still lists it; SEQUENCE tells calendar apps the cancellation is newer
# than the confirmed copy they hold (Event has no "modified" time to count edits with).
CANCELLED_SEQUENCE = 1

# US daylight-saving rules since 2007: second Sunday in March to first Sunday in November.
VTIMEZONE = (
    "BEGIN:VTIMEZONE",
    f"TZID:{TIMEZONE_NAME}",
    "BEGIN:DAYLIGHT",
    "TZOFFSETFROM:-0500",
    "TZOFFSETTO:-0400",
    "TZNAME:EDT",
    "DTSTART:19700308T020000",
    "RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=2SU",
    "END:DAYLIGHT",
    "BEGIN:STANDARD",
    "TZOFFSETFROM:-0400",
    "TZOFFSETTO:-0500",
    "TZNAME:EST",
    "DTSTART:19701101T020000",
    "RRULE:FREQ=YEARLY;BYMONTH=11;BYDAY=1SU",
    "END:STANDARD",
    "END:VTIMEZONE",
)
_ZONE = ZoneInfo(TIMEZONE_NAME)


def existing_token(user):
    """``user``'s calendar token, or None if they have not made one. Read-only: a page view must not
    write, so the settings page uses this and the token is made by an explicit POST."""
    return (
        ProfileDetails.objects.filter(user=user).values_list("calendar_token", flat=True).first()
        or None
    )


def token_for(user) -> str:
    """``user``'s calendar token, made now if they do not have one (call it from a POST)."""
    details = profile_for(user)
    if not details.calendar_token:
        details.calendar_token = secrets.token_urlsafe(32)
        details.save(update_fields=["calendar_token"])
    return details.calendar_token


def regenerate_token(user) -> str:
    """Replace ``user``'s token; the old address stops working at once. Returns the new token."""
    details = profile_for(user)
    details.calendar_token = secrets.token_urlsafe(32)
    details.save(update_fields=["calendar_token"])
    return details.calendar_token


def user_for_token(token):
    """The active user who owns ``token``, or None."""
    details = (
        ProfileDetails.objects.select_related("user")
        .filter(calendar_token=token, user__is_active=True)
        .first()
    )
    if details is None or bans.is_suspended(details.user):
        return None  # a suspended student's feed is refused like an unknown one
    return details.user


def feed_events(user, *, now=None):
    """The events in ``user``'s feed: registered for or hosted, not archived, not long past."""
    now = now or timezone.now()
    registered = EventRegistration.objects.filter(
        user=user,
        status__in=[EventRegistration.Status.REGISTERED, EventRegistration.Status.COMPLETED],
    ).values("event_id")
    return (
        Event.objects.filter(Q(pk__in=registered) | Q(created_by=user))
        # Only what the student can still see: a friends-only session they registered for before
        # being unfriended, or a members-only event after leaving the club, is gone from the feed
        # just as it is a 404 on the site.
        .filter(pk__in=visible_events_for(user).values("pk"))
        .exclude(status=Event.Status.ARCHIVED)
        .filter(end_time__gte=now - datetime.timedelta(days=KEEP_PAST_DAYS))
        .select_related("club", "building")
        .order_by("start_time", "pk")
    )


def _local_line(name, moment) -> str:
    return f"{name};TZID={TIMEZONE_NAME}:{moment.astimezone(_ZONE).strftime('%Y%m%dT%H%M%S')}"


def feed_ics(user, *, request, now=None) -> str:
    """The feed as a complete ``.ics`` file (CRLF line endings)."""
    now = now or timezone.now()
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:{PRODID}",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{CALENDAR_NAME}",
        f"X-WR-TIMEZONE:{TIMEZONE_NAME}",
        *VTIMEZONE,
    ]
    for event in feed_events(user, now=now):
        event_url = request.build_absolute_uri(reverse("event_detail", args=[event.pk]))
        lines += vevent_lines(
            event,
            event_url=event_url,
            now=now,
            moment_line=_local_line,
            sequence=CANCELLED_SEQUENCE if event.status == Event.Status.CANCELLED else 0,
        )
    lines.append("END:VCALENDAR")
    return fold_lines(lines)


def subscription_links(request, token) -> dict:
    """The ``webcal://`` address and the "add to" links for each calendar app."""
    https = request.build_absolute_uri(reverse("calendar_feed", args=[token]))
    webcal = "webcal://" + https.split("://", 1)[1]
    return {
        "https": https,
        "webcal": webcal,
        "google": f"https://calendar.google.com/calendar/r?cid={quote(webcal, safe='')}",
        "outlook": "https://outlook.live.com/calendar/0/addfromweb?url="
        f"{quote(https, safe='')}&name={quote(CALENDAR_NAME)}",
    }

"""Read-side helpers for the Profile page (Phase 19f D, Group B).

Shapes what the redesigned Profile shows next to Group A's and Group D's data:
the initials avatar, the "My events" rows and the Saved / Clubs / Events
counts. Registration, membership and favourite rules all stay with their
owners; this module only reads.
"""

from django.utils import timezone
from django.utils.dateformat import format as format_date

from .models import Club, ClubMembership, EventRegistration, Favorite

UPCOMING_STATUSES = (EventRegistration.Status.REGISTERED, EventRegistration.Status.WAITLISTED)


def initials(user) -> str:
    """First letter of the first and last names, uppercase ("JT" for Jordan
    Testuser); the first two characters of the username when either name is
    missing."""
    first = (user.first_name or "").strip()
    last = (user.last_name or "").strip()
    if first and last:
        return (first[0] + last[0]).upper()
    return (user.username or "?")[:2].upper()


def _upcoming_registrations(user, now):
    return EventRegistration.objects.filter(
        user=user, status__in=UPCOMING_STATUSES, event__end_time__gte=now
    )


def _pill(registration):
    event = registration.event
    if event.status == event.Status.CANCELLED:
        return {"text": "Cancelled", "tone": "warn"}
    if registration.status == EventRegistration.Status.WAITLISTED:
        return {"text": "Waitlisted", "tone": "food"}
    if event.club_id is None:
        return {"text": "Joined", "tone": "acc"}
    return {"text": "Going", "tone": "rest"}


def my_events(user, *, now, limit=3) -> list[dict]:
    """The user's next ``limit`` registered or waitlisted events that have
    not ended, soonest first. Each row: ``event``, ``weekday`` ("FRI"),
    ``day`` ("16"), ``time`` ("12:00 PM"), ``place`` (building, else the
    free-text location, else "study group" for a club-less session) and a
    ``pill`` (``{"text", "tone"}``: Cancelled, Waitlisted, Joined or Going).
    Times are local (campus) time."""
    registrations = (
        _upcoming_registrations(user, now)
        .select_related("event", "event__building", "event__club")
        .order_by("event__start_time")[:limit]
    )
    rows = []
    for registration in registrations:
        event = registration.event
        start = timezone.localtime(event.start_time)
        if event.building_id:
            place = event.building.name
        elif event.location_detail:
            place = event.location_detail
        elif event.club_id is None:
            place = "study group"
        else:
            place = ""
        rows.append(
            {
                "event": event,
                "weekday": format_date(start, "D").upper(),
                "day": format_date(start, "j"),
                "time": format_date(start, "g:i A"),
                "place": place,
                "pill": _pill(registration),
            }
        )
    return rows


def stats(user, *, now) -> dict:
    """``{"saved", "clubs", "events"}`` for the Profile card: every
    favourite, active memberships of approved clubs, and the same upcoming
    registrations ``my_events`` lists."""
    return {
        "saved": Favorite.objects.filter(user=user).count(),
        "clubs": ClubMembership.objects.filter(
            user=user, status=ClubMembership.Status.ACTIVE, club__in=Club.objects.visible()
        ).count(),
        "events": _upcoming_registrations(user, now).count(),
    }

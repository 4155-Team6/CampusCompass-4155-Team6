"""Read-side helper for the Study groups cards (Phase 19g, Group B).

Group A's ``events.study_sessions_for`` decides which sessions a viewer may
see (including friends-only visibility) and ``events.register_for_event``
decides who gets a seat or a waitlist place. This module never re-decides
either: it takes the sessions ``study_list`` already filtered and shapes one
card each (seats taken, the host's initials avatar, a status pill and the
button the viewer would expect). The capacity and waitlist reading here is
display-only; a Join that the rules refuse still gets Group A's message
from ``event_register``.
"""

from collections import defaultdict
from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from django.utils.dateformat import format as format_date

from .events import visible_events_for
from .models import Event, EventRegistration, UserAccount
from .profile_display import initials

DOTS_MAX = 12
STARTS_SOON_MINUTES = 60


def _clock(moment) -> str:
    return format_date(moment, "g:i A")


def _day(moment) -> str:
    return format_date(moment, "D j M")


def _time_range(start, end) -> str:
    """ "4:00 to 6:00 PM" or "10:00 AM to 12:00 PM" (local times, same day)."""
    if format_date(start, "A") == format_date(end, "A"):
        return f"{format_date(start, 'g:i')} to {_clock(end)}"
    return f"{_clock(start)} to {_clock(end)}"


def _when(start, today) -> str:
    """ "Today, 6:30 PM", "Tomorrow, 9:00 AM" or "Sat 17 Oct, 10:00 AM"."""
    if start.date() == today:
        return f"Today, {_clock(start)}"
    if start.date() == today + timedelta(days=1):
        return f"Tomorrow, {_clock(start)}"
    return f"{_day(start)}, {_clock(start)}"


def _place(event) -> str:
    if event.building_id and event.location_detail:
        return f"{event.building.name}, {event.location_detail}"
    if event.building_id:
        return event.building.name
    if event.location_detail:
        return event.location_detail
    return event.get_meeting_mode_display()


def _seats_text(taken, capacity, waitlisted) -> str:
    if capacity is None:
        return f"{taken} going"
    if taken >= capacity:
        return f"Full · {waitlisted} on waitlist" if waitlisted else "Full"
    return f"{taken} of {capacity} seats taken"


def _status_pill(viewer_status, start, end, now, today):
    if viewer_status == "registered":
        return {"text": "You're in", "tone": "acc"}
    if viewer_status == "waitlisted":
        return {"text": "On the waitlist", "tone": "food"}
    if start <= now < end:
        return {"text": "Happening now", "tone": "rest"}
    minutes = int((start - now).total_seconds() // 60)
    if 0 <= minutes < STARTS_SOON_MINUTES:
        return {"text": f"Starts in {minutes} min", "tone": "rest"}
    return {"text": _when(timezone.localtime(start), today), "tone": "mute"}


def _action(event, viewer_status, full, waitlist_room):
    """The card's one button: a link, a POST form, or a disabled "Full"."""
    if viewer_status == "anonymous":
        return {
            "kind": "link",
            "label": "Sign in to join",
            "url": f"{reverse('login')}?next={reverse('study')}",
        }
    if viewer_status == "host":
        return {"kind": "link", "label": "Manage", "url": reverse("event_detail", args=[event.pk])}
    if viewer_status == "invited":
        return {"kind": "link", "label": "Respond", "url": reverse("event_detail", args=[event.pk])}
    if viewer_status == "registered":
        return {
            "kind": "post",
            "label": "Leave",
            "url": reverse("event_unregister", args=[event.pk]),
            "style": "danger",
        }
    if viewer_status == "waitlisted":
        return {
            "kind": "post",
            "label": "Leave waitlist",
            "url": reverse("event_unregister", args=[event.pk]),
            "style": "quiet",
        }
    if full and waitlist_room:
        return {
            "kind": "post",
            "label": "Join waitlist",
            "url": reverse("event_register", args=[event.pk]),
            "style": "quiet",
        }
    if full:
        return {"kind": "disabled", "label": "Full"}
    return {
        "kind": "post",
        "label": "Join",
        "url": reverse("event_register", args=[event.pk]),
        "style": "primary",
    }


def _host_color(host) -> str:
    if host is None:
        return UserAccount.AvatarColor.GREEN
    try:
        return host.account.avatar_color
    except UserAccount.DoesNotExist:
        return UserAccount.AvatarColor.GREEN


def session_cards(viewer, sessions, *, now) -> list[dict]:
    """One card per session in ``sessions`` (``study_list``'s filtered,
    sorted list), in the same order.

    Two queries however many sessions: the sessions' open registrations
    (seat counts and the viewer's own status together), and one re-fetch of
    the sessions with their host and the host's ``UserAccount``. Each card has ``event``, ``course_tag``, ``place``,
    ``host_name``, ``host_initials``, ``host_color``, ``time_text``,
    ``taken``, ``capacity``, ``waitlisted``, ``dots`` (booleans, or None
    when there is no capacity or it is over 12), ``seats_text``,
    ``viewer_status`` (host, registered, waitlisted, invited, none or
    anonymous), ``status_pill`` and ``action``.
    """
    ids = [session.pk for session in sessions]
    if not ids:
        return []
    # One query for both the seat counts and the viewer's own status: a
    # page lists a handful of sessions, so reading their open registration
    # rows is cheaper than a grouped count plus a second per-viewer query.
    signed_in = viewer is not None and getattr(viewer, "is_authenticated", False)
    counts = defaultdict(int)
    own = {}
    for event_id, status, user_id in EventRegistration.objects.filter(
        event_id__in=ids,
        status__in=[
            EventRegistration.Status.REGISTERED,
            EventRegistration.Status.WAITLISTED,
            EventRegistration.Status.INVITED,
        ],
    ).values_list("event_id", "status", "user_id"):
        counts[(event_id, status)] += 1
        if signed_in and user_id == viewer.pk:
            own[event_id] = status

    fetched = Event.objects.filter(pk__in=ids).select_related(
        "building", "created_by", "created_by__account"
    )
    by_id = {event.pk: event for event in fetched}
    today = timezone.localdate(now)

    cards = []
    for session in sessions:
        event = by_id.get(session.pk, session)
        host = event.created_by
        taken = counts[(event.pk, EventRegistration.Status.REGISTERED)]
        waitlisted = counts[(event.pk, EventRegistration.Status.WAITLISTED)]
        capacity = event.capacity
        full = capacity is not None and taken >= capacity
        if not signed_in:
            viewer_status = "anonymous"
        elif event.created_by_id == viewer.pk:
            viewer_status = "host"
        elif own.get(event.pk) in (
            EventRegistration.Status.REGISTERED,
            EventRegistration.Status.WAITLISTED,
            EventRegistration.Status.INVITED,
        ):
            viewer_status = own[event.pk]
        else:
            viewer_status = "none"

        start = timezone.localtime(event.start_time)
        end = timezone.localtime(event.end_time)
        if start.date() == end.date():
            time_text = _time_range(start, end)
        else:
            time_text = f"{_day(start)}, {_clock(start)}"
        if viewer_status in ("registered", "waitlisted") and start.date() == end.date():
            # The pill says "You're in" rather than the date, so the date goes here.
            time_text = f"{_day(start)}, {time_text}"

        cards.append(
            {
                "event": event,
                "course_tag": event.course_tag,
                "place": _place(event),
                "host_name": (host.first_name or host.username) if host else "a former student",
                "host_initials": initials(host) if host else "?",
                "host_color": _host_color(host),
                "time_text": time_text,
                "taken": taken,
                "capacity": capacity,
                "waitlisted": waitlisted,
                "dots": (
                    [i < taken for i in range(capacity)]
                    if capacity is not None and 0 < capacity <= DOTS_MAX
                    else None
                ),
                "seats_text": _seats_text(taken, capacity, waitlisted),
                "viewer_status": viewer_status,
                "status_pill": _status_pill(
                    viewer_status, event.start_time, event.end_time, now, today
                ),
                "action": _action(event, viewer_status, full, event.waitlist_cap > waitlisted),
            }
        )
    return cards


def your_sessions(viewer, *, now, limit=3) -> list[dict]:
    """The viewer's registered, club-less sessions that have not ended,
    soonest first, limited to sessions ``visible_events_for`` still lets them
    see (so a friends-only session never leaks after an unfriending). Each
    row: ``event``, ``when`` ("Sun 18 Oct, 3:00 PM") and ``place``."""
    if viewer is None or not getattr(viewer, "is_authenticated", False):
        return []
    sessions = (
        visible_events_for(viewer)
        .filter(
            club__isnull=True,
            end_time__gte=now,
            registrations__user=viewer,
            registrations__status=EventRegistration.Status.REGISTERED,
        )
        .exclude(status=Event.Status.ARCHIVED)
        .order_by("start_time")[:limit]
    )
    return [
        {
            "event": event,
            "when": f"{_day(timezone.localtime(event.start_time))}, "
            f"{_clock(timezone.localtime(event.start_time))}",
            "place": _place(event),
        }
        for event in sessions
    ]

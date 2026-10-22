"""The cards on the Study groups page (Phase 19g): each session with its seats, its host, and the
one action this viewer gets, built in a fixed number of queries however many sessions are listed
(seat counts and the viewer's registrations are one grouped query each; the host comes in through
``select_related`` in ``events.study_sessions_for``). Read-only.

The Join / Waitlist / Leave / full decision is ``events.session_action``, which shares its seat
rule with ``register_for_event``; nothing here restates it.

Privacy: a host's name is shown only to the host ("You") and to that host's accepted friends, the
same people who see each other's names on a session page. Everyone else sees "a student". No
attendee names are read at all: only counts per session.
"""

from datetime import timedelta

from django.db.models import Count, Q

from .events import session_action
from .friends import friend_ids_of
from .models import Event, EventRegistration

MAX_SEAT_DOTS = 12
# A session starting within this long gets a "Starts in 40 minutes" pill instead of its date.
SOON = timedelta(hours=6)


def _counts(event_ids):
    """``{event_id: (registered, waitlisted)}`` in one grouped query."""
    counts = {}
    rows = (
        EventRegistration.objects.filter(
            event_id__in=event_ids,
            status__in=[EventRegistration.Status.REGISTERED, EventRegistration.Status.WAITLISTED],
        )
        .values("event_id")
        .annotate(
            registered=Count("id", filter=Q(status=EventRegistration.Status.REGISTERED)),
            waitlisted=Count("id", filter=Q(status=EventRegistration.Status.WAITLISTED)),
        )
    )
    for row in rows:
        counts[row["event_id"]] = (row["registered"], row["waitlisted"])
    return counts


def _viewer_registrations(user, event_ids):
    """``{event_id: (status, waitlist_position)}`` for the signed-in viewer, in one query."""
    rows = EventRegistration.objects.filter(user=user, event_id__in=event_ids).values_list(
        "event_id", "status", "waitlist_position"
    )
    return {event_id: (status, position) for event_id, status, position in rows}


def _initials(user):
    first, last = (user.first_name or "").strip(), (user.last_name or "").strip()
    if first and last:
        return (first[0] + last[0]).upper()
    return (first or last or user.username)[:2].upper()


def _seats(event, registered):
    """The seat text and dots: ``{"text", "dots": [bool, ...] or None, "taken", "capacity"}``."""
    if not event.capacity:
        return {
            "text": f"{registered} going, no seat limit",
            "dots": None,
            "taken": registered,
            "capacity": None,
        }
    taken = min(registered, event.capacity)
    dots = (
        [index < taken for index in range(event.capacity)]
        if event.capacity <= MAX_SEAT_DOTS
        else None
    )
    return {
        "text": (
            f"{registered} of {event.capacity} seats taken"
            if registered < event.capacity
            else f"Full: {event.capacity} of {event.capacity} seats taken"
        ),
        "dots": dots,
        "taken": taken,
        "capacity": event.capacity,
    }


def _host(event, user, friend_ids):
    """How the host is shown to this viewer: ``{"label", "initials", "named"}``."""
    host = event.created_by
    if host is None:
        return {"label": "Hosted by a student", "initials": "", "named": False}
    if user.is_authenticated and host.pk == user.pk:
        return {"label": "You're hosting", "initials": _initials(host), "named": True}
    if host.pk in friend_ids:
        name = host.get_full_name() or host.username
        return {"label": f"Hosted by {name}", "initials": _initials(host), "named": True}
    return {"label": "Hosted by a student", "initials": "", "named": False}


def build_cards(user, sessions, now):
    """One dict per session in ``sessions`` (a list of Event, host and building already joined):
    ``event``, ``seats``, ``host``, ``action`` (key), ``action_detail``."""
    event_ids = [event.pk for event in sessions]
    signed_in = user.is_authenticated
    counts = _counts(event_ids) if event_ids else {}
    mine = _viewer_registrations(user, event_ids) if signed_in and event_ids else {}
    friend_ids = set(friend_ids_of(user)) if signed_in and event_ids else set()
    cards = []
    for event in sessions:
        registered, waitlisted = counts.get(event.pk, (0, 0))
        is_host = signed_in and event.created_by_id == user.pk
        if signed_in:
            action, detail = session_action(
                event, mine.get(event.pk), registered, waitlisted, user_is_host=is_host, now=now
            )
        else:
            action, detail = "sign_in", None
            if event.status != Event.Status.ACTIVE:
                action, detail = "closed", event.status
            elif event.end_time <= now:
                action, detail = "ended", None
        cards.append(
            {
                "event": event,
                "seats": _seats(event, registered),
                "host": _host(event, user, friend_ids),
                "action": action,
                "action_detail": detail,
                "soon": now < event.start_time <= now + SOON,
            }
        )
    return cards


def your_sessions(user, now):
    """The viewer's upcoming study sessions (hosting, registered or waitlisted), soonest first, in
    one query. Empty for a signed-out viewer."""
    if not user.is_authenticated:
        return []
    return list(
        Event.objects.filter(club__isnull=True, end_time__gte=now, status=Event.Status.ACTIVE)
        .filter(
            Q(created_by=user)
            | Q(
                registrations__user=user,
                registrations__status__in=[
                    EventRegistration.Status.REGISTERED,
                    EventRegistration.Status.WAITLISTED,
                ],
            )
        )
        .select_related("building")
        .distinct()
        .order_by("start_time")[:6]
    )

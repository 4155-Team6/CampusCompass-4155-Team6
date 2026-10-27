"""Grouped activity for hosts and officers (task 13, docs/redesign/Notifications-Grouped.dc.html).

Joins, leaves and waitlist sign-ups on an event are logged as ``EventActivity`` rows (``record``,
called beside each registration change). A host, or an officer whose role may post events, sees them on
the notifications page as **one row per event**, not one notification per person: "Alex Li and 2 others
joined, 1 left, 2 on the waitlist", the latest change, how full the event is, and how many are new. A
row moves to the top when something new happens. Each person has their own read state per event
(``ActivityGroupState``); opening the event's activity page marks that one group read.

The summary counts the last ``WINDOW_DAYS`` days; "new" is what happened after the viewer last opened
that group (everything, for a group never opened). A person's own joins and leaves are not shown to
them. Nothing here sends an email or touches the bell's count.
"""

from collections import defaultdict
from datetime import timedelta

from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.utils import timezone

from .list_search import matches
from .models import ActivityGroupState, Event, EventActivity, EventRegistration

WINDOW_DAYS = 14
MAX_GROUPS = 30  # events shown on the notifications page
MAX_ROWS_READ = 1000  # activity rows read to build them
DETAIL_PAGE_SIZE = 50
Kind = EventActivity.Kind


def record(event, user, kind) -> EventActivity:
    """Log that ``user`` joined, left or joined the waitlist of ``event``."""
    return EventActivity.objects.create(event=event, user=user, kind=kind)


def managed_events(user, *, now=None):
    """Events ``user`` may manage that are still worth watching: a club event where their role may
    post events, or a study session they host (the rule ``events.user_can_manage_event`` applies),
    that ended within the window and is not cancelled."""
    now = now or timezone.now()
    return Event.objects.filter(
        Q(club__isnull=True, created_by=user)
        | Q(
            club__memberships__user=user,
            club__memberships__status="active",
            club__memberships__role__can_post_events=True,
        ),
        status=Event.Status.ACTIVE,
        end_time__gte=now - timedelta(days=WINDOW_DAYS),
    ).distinct()


def display_name(user) -> str:
    return user.get_full_name() or user.username


def _joined_phrase(names) -> str:
    """ "Alex Li joined", "Alex Li and Kai Patel joined", "Alex Li and 3 others joined"."""
    if len(names) == 1:
        return f"{names[0]} joined"
    if len(names) == 2:
        return f"{names[0]} and {names[1]} joined"
    others = len(names) - 1
    return f"{names[0]} and {others} other{'s' if others != 1 else ''} joined"


def _summary(rows) -> str:
    """The group's one-line summary from its activity (newest first), e.g.
    "Alex Li and 2 others joined, 1 left, 2 on the waitlist"."""
    parts = []
    by_kind = defaultdict(list)
    for row in rows:
        if row.user_id not in {u.pk for u in by_kind[row.kind]}:
            by_kind[row.kind].append(row.user)
    if by_kind[Kind.JOINED]:
        parts.append(_joined_phrase([display_name(u) for u in by_kind[Kind.JOINED]]))
    if by_kind[Kind.LEFT]:
        parts.append(f"{len(by_kind[Kind.LEFT])} left")
    if by_kind[Kind.WAITLISTED]:
        parts.append(f"{len(by_kind[Kind.WAITLISTED])} on the waitlist")
    return ", ".join(parts)


def _latest_phrase(row) -> str:
    action = {
        Kind.JOINED: "joined",
        Kind.LEFT: "left",
        Kind.WAITLISTED: "joined the waitlist",
    }[row.kind]
    return f"{display_name(row.user)} {action}"


def groups_for(user, *, query="", scope="all", now=None):
    """The viewer's activity groups, newest activity first: a list of dicts with ``event``, ``summary``,
    ``latest`` (the newest change's sentence), ``latest_at``, ``new`` (how many changes since they last
    opened it), ``going`` and ``capacity``. ``scope`` is ``all``, ``events`` (club events) or ``study``
    (sessions); ``query`` keeps groups whose event, club or people match every word. A constant number
    of queries however many events or changes there are."""
    now = now or timezone.now()
    events = {
        e.pk: e
        for e in managed_events(user, now=now).select_related("club")
        if scope == "all" or (scope == "events") == (e.club_id is not None)
    }
    if not events:
        return []
    rows = list(
        EventActivity.objects.filter(
            event_id__in=events, created_at__gte=now - timedelta(days=WINDOW_DAYS)
        )
        .exclude(user=user)
        .select_related("user")
        .order_by("-created_at", "-id")[:MAX_ROWS_READ]
    )
    by_event = defaultdict(list)
    for row in rows:
        by_event[row.event_id].append(row)
    read_at = dict(
        ActivityGroupState.objects.filter(user=user, event_id__in=by_event).values_list(
            "event_id", "last_read_at"
        )
    )
    going = dict(
        EventRegistration.objects.filter(
            event_id__in=by_event, status=EventRegistration.Status.REGISTERED
        )
        .values_list("event_id")
        .annotate(n=Count("pk"))
    )
    groups = []
    for event_id, event_rows in by_event.items():
        event = events[event_id]
        if query and not matches(
            query,
            event.title,
            event.club.name if event.club_id else "",
            *[display_name(r.user) + " " + r.user.username for r in event_rows],
        ):
            continue
        since = read_at.get(event_id)
        groups.append(
            {
                "event": event,
                "summary": _summary(event_rows),
                "latest": _latest_phrase(event_rows[0]),
                "latest_at": event_rows[0].created_at,
                "new": sum(1 for r in event_rows if since is None or r.created_at > since),
                "going": going.get(event_id, 0),
                "capacity": event.capacity,
            }
        )
    groups.sort(key=lambda g: g["latest_at"], reverse=True)
    return groups[:MAX_GROUPS]


def detail_page(user, event, page_number, *, now=None):
    """What the event's activity page shows: the paged changes (newest first, each marked new or not
    against when the viewer last opened it) and their read time before this visit."""
    now = now or timezone.now()
    state = ActivityGroupState.objects.filter(user=user, event=event).first()
    since = state.last_read_at if state else None
    log = (
        EventActivity.objects.filter(event=event, created_at__gte=now - timedelta(days=WINDOW_DAYS))
        .exclude(user=user)
        .select_related("user")
    )
    page = Paginator(log, DETAIL_PAGE_SIZE).get_page(page_number)
    rows = [
        {
            "row": row,
            "name": display_name(row.user),
            "is_new": since is None or row.created_at > since,
        }
        for row in page
    ]
    return page, rows


def mark_read(user, event, *, now=None) -> None:
    """The viewer has opened ``event``'s group: what was there is no longer new."""
    ActivityGroupState.objects.update_or_create(
        user=user, event=event, defaults={"last_read_at": now or timezone.now()}
    )


def mark_all_read(user, *, now=None) -> None:
    """ "Mark all as read": every group the viewer has activity in is read."""
    now = now or timezone.now()
    for event in managed_events(user, now=now):
        if EventActivity.objects.filter(event=event).exclude(user=user).exists():
            mark_read(user, event, now=now)

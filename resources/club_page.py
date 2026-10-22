"""What the club page shows beyond the club row itself (Phase 18 tasks 8-9, Group B).

Read-only presentation helpers for ``club_detail.html``, in the style of
``resource_page.py``: the header's logo letter and meta line, the club's events
with the action each row offers, the pinned announcement and the "new" badge,
the sidebar's members preview, and the Manage tab's gating, role note and event
list. Nothing here writes or touches a model's schema.

Who may do what is Group D's rule (``clubs.user_has_club_permission`` and its
wrappers); this module only reads it, and the server-side checks in
``views.py`` and ``event_views.py`` are what actually refuse an action. Built
to ``docs/design/clubs/design-spec.md``; the sub-plan is
``docs/pipeline/group-b/19-phase18-tasks-8-10-plan.md``.
"""

from datetime import timedelta

from django.db.models import Count
from django.utils import dateformat, timezone

from .announcements import user_can_post_announcements
from .club_pages import _event_place, _spots_text
from .clubs import (
    user_can_edit_club_info,
    user_can_post_events,
    user_has_club_permission,
    user_is_club_president,
)
from .events import visible_events_for
from .models import Club, Event, EventRegistration
from .templatetags.club_extras import is_active_member, roster

# The "new" badge on the Announcements tab counts posts from the last week:
# there is no per-student read state for announcements (plan J-6).
NEW_ANNOUNCEMENT_DAYS = 7
UPCOMING_SHOWN = 20
PAST_SHOWN = 5
OVERVIEW_EVENTS_SHOWN = 3
MEMBERS_PREVIEW_SHOWN = 3
MANAGE_EVENTS_SHOWN = 20

_REGISTERED = EventRegistration.Status.REGISTERED
_WAITLISTED = EventRegistration.Status.WAITLISTED

# Manage sections that can be hidden, in the order the hidden note lists them.
_HIDEABLE_SECTIONS = (
    ("can_post_events", "events"),
    ("can_manage_members", "members"),
    ("can_approve_members", "join requests"),
    ("can_post_announcements", "announcements"),
    ("is_president", "the danger zone"),
)

# What a role can do, in the order the role note says it.
_ABILITIES = (
    ("can_edit_info", "edit club info"),
    ("can_post_events", "post events"),
    ("can_post_announcements", "post announcements"),
    ("can_approve_members", "approve join requests"),
    ("can_manage_members", "manage members"),
)


def logo_letter(club):
    """The first letter or digit of the club's name, upper-cased, or "?"."""
    return next((char.upper() for char in club.name if char.isalnum()), "?")


def header_meta(club, member_count):
    """ "1 member" / "N members", then " · <meeting info>" when it is set."""
    text = f"{member_count} member{'' if member_count == 1 else 's'}"
    if club.meeting_info.strip():
        text += " · " + club.meeting_info.strip()
    return text


def _registration_counts(event_ids):
    """``{event_id: {"registered": n, "waitlisted": n}}`` in one grouped query."""
    counts = {}
    rows = (
        EventRegistration.objects.filter(
            event_id__in=event_ids, status__in=[_REGISTERED, _WAITLISTED]
        )
        .order_by()
        .values_list("event_id", "status")
        .annotate(total=Count("id"))
    )
    for event_id, status, total in rows:
        counts.setdefault(event_id, {})[status] = total
    return counts


def _row_state(event, now, registered, waitlisted, own_status):
    """Which action an event row offers; the first rule that applies wins."""
    if event.status == Event.Status.CANCELLED:
        return "cancelled"
    if event.end_time <= now:
        return "past"
    if own_status == _REGISTERED:
        return "registered"
    if own_status == _WAITLISTED:
        return "waitlisted"
    if event.capacity is None or registered < event.capacity:
        return "register"
    if waitlisted < event.waitlist_cap:
        return "waitlist"
    return "full"


def club_events(viewer, club, now):
    """The club's events this viewer may see, as rows for ``_club_event_row.html``.

    Returns ``{"upcoming": [...], "past": [...], "upcoming_count": int}``.
    Upcoming is every not-yet-ended, non-archived event (cancelled ones stay,
    struck through), soonest first, at most ``UPCOMING_SHOWN``; past is the
    newest ``PAST_SHOWN`` that ended. ``upcoming_count`` counts only the active
    upcoming rows (the Events tab's number). Members-only events are left out
    for non-members by ``events.visible_events_for``. Four queries however many
    events: the two lists, one grouped registration count, and the viewer's own
    registrations.
    """
    base = (
        visible_events_for(viewer)
        .filter(club=club)
        .exclude(status=Event.Status.ARCHIVED)
        .select_related("building", "resource")
    )
    upcoming = list(base.filter(end_time__gt=now).order_by("start_time", "id")[:UPCOMING_SHOWN])
    past = list(base.filter(end_time__lte=now).order_by("-start_time")[:PAST_SHOWN])
    events = upcoming + past
    ids = [event.pk for event in events]
    counts = _registration_counts(ids)
    own = {}
    if getattr(viewer, "is_authenticated", False):
        own = dict(
            EventRegistration.objects.filter(
                user=viewer, event_id__in=ids, status__in=[_REGISTERED, _WAITLISTED]
            ).values_list("event_id", "status")
        )

    def row(event):
        registered = counts.get(event.pk, {}).get(_REGISTERED, 0)
        waitlisted = counts.get(event.pk, {}).get(_WAITLISTED, 0)
        return {
            "event": event,
            "place": _event_place(event),
            "spots": _spots_text(event, registered),
            "state": _row_state(event, now, registered, waitlisted, own.get(event.pk)),
        }

    return {
        "upcoming": [row(event) for event in upcoming],
        "past": [row(event) for event in past],
        "upcoming_count": sum(1 for event in upcoming if event.status == Event.Status.ACTIVE),
    }


def pinned_announcement(announcements):
    """The first pinned announcement in ``announcements``, or None."""
    return next((item for item in announcements if item.pinned), None)


def new_announcement_count(announcements, now):
    """How many of ``announcements`` were posted in the last week."""
    since = now - timedelta(days=NEW_ANNOUNCEMENT_DAYS)
    return sum(1 for item in announcements if item.created_at >= since)


def members_preview(club, viewer):
    """The sidebar's first few member names, for active members only.

    ``{"members": [...], "more": int, "all": [...]}`` for an active member of the
    club, else None: member names are for members (officers are public, shown
    elsewhere). ``all`` is the full roster (``club_extras.roster``), read once
    and reused by the Members tab and the Manage tab's member list.
    """
    if not is_active_member(viewer, club):
        return None
    everyone = list(roster(club))
    return {
        "members": everyone[:MEMBERS_PREVIEW_SHOWN],
        "more": max(len(everyone) - MEMBERS_PREVIEW_SHOWN, 0),
        "all": everyone,
    }


def manage_flags(user, club):
    """Which Manage sections ``user`` gets on ``club`` (plan section 4).

    Every flag is read through Group D's permission functions, so a custom role
    with a flag switched on in the admin gets that section, and D's president
    fallback for the two member flags still applies. ``any`` is whether the
    Manage tab shows at all: some section is allowed and the club is approved.
    """
    flags = {
        "can_edit_info": user_can_edit_club_info(user, club),
        "can_post_events": user_can_post_events(user, club),
        "can_manage_members": user_has_club_permission(user, club, "can_manage_members"),
        "can_approve_members": user_has_club_permission(user, club, "can_approve_members"),
        "can_post_announcements": user_can_post_announcements(user, club),
        "is_president": user_is_club_president(user, club),
    }
    flags["any"] = any(flags.values()) and club.status == Club.Status.APPROVED
    return flags


def manage_events(club, now):
    """The Manage tab's "Events you can manage" rows: the club's active events
    that have not ended, soonest first, at most ``MANAGE_EVENTS_SHOWN``.

    Each row is ``{"event", "line"}``, where ``line`` reads
    "Oct 15 · 6:00 PM · 16 registered", or "Oct 22 · 5:30 PM · Full, 3 on the
    waitlist" once the event is full. Two queries (the events, then one grouped
    registration count). Callers only ask for this when the viewer may post
    events for the club.
    """
    events = list(
        Event.objects.filter(club=club, status=Event.Status.ACTIVE, end_time__gt=now).order_by(
            "start_time", "id"
        )[:MANAGE_EVENTS_SHOWN]
    )
    counts = _registration_counts([event.pk for event in events])
    rows = []
    for event in events:
        registered = counts.get(event.pk, {}).get(_REGISTERED, 0)
        waitlisted = counts.get(event.pk, {}).get(_WAITLISTED, 0)
        when = dateformat.format(timezone.localtime(event.start_time), "M j · g:i A")
        if event.capacity is not None and registered >= event.capacity:
            status = f"Full, {waitlisted} on the waitlist"
        else:
            status = f"{registered} registered"
        rows.append({"event": event, "line": f"{when} · {status}"})
    return rows


def manage_sections(flags):
    """The Manage sections this viewer gets, in page order, as ``{"id", "label"}``
    for the section nav. A section the role lacks is left out, not greyed out."""
    sections = (
        ("can_edit_info", "manage-info", "Club info"),
        ("can_post_events", "manage-events", "Events"),
        ("can_manage_members", "manage-members", "Members"),
        ("can_approve_members", "manage-requests", "Join requests"),
        ("can_post_announcements", "manage-announcements", "Announcements"),
        ("is_president", "manage-danger", "Danger zone"),
    )
    if not flags.get("any"):
        return []
    return [{"id": id_, "label": label} for flag, id_, label in sections if flags.get(flag)]


def _join(items):
    """ "a", "a and b", "a, b and c"."""
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def role_note(flags):
    """The "Your role" card's sentence, built from what the role can do.

    For example, a default Officer gets "You can edit club info, post events and
    post announcements. Member tools need a Vice President or the President."
    (plan J-10: the design spec's copy predates Officers posting announcements).
    """
    abilities = [text for flag, text in _ABILITIES if flags.get(flag)]
    if not abilities:
        return ""
    note = f"You can {_join(abilities)}."
    if not (flags.get("can_manage_members") or flags.get("can_approve_members")):
        note += " Member tools need a Vice President or the President."
    if flags.get("is_president"):
        note += " You can also transfer the presidency."
    return note


def hidden_note(flags):
    """Why some Manage sections are missing, or None when none are.

    A default Officer gets exactly "Members, join requests and the danger zone
    are hidden because your role does not include them." (the design-spec copy).
    """
    hidden = [name for flag, name in _HIDEABLE_SECTIONS if not flags.get(flag)]
    if not hidden:
        return None
    if len(hidden) == 1:
        note = f"{hidden[0]} is hidden because your role does not include it."
    else:
        note = f"{_join(hidden)} are hidden because your role does not include them."
    return note[0].upper() + note[1:]


def build_club_page(club, viewer, *, announcements, member_count, now=None):
    """Everything the Phase 18 club page adds, in one dict for the template.

    ``announcements`` is what the viewer may see (``visible_announcements_for``,
    already a list) and ``member_count`` the number of active members; both are
    computed once by the view and reused here.
    """
    now = now or timezone.now()
    events = club_events(viewer, club, now)
    flags = manage_flags(viewer, club)
    return {
        "logo_letter": logo_letter(club),
        "header_meta": header_meta(club, member_count),
        "member_count": member_count,
        "club_events": events,
        "overview_events": events["upcoming"][:OVERVIEW_EVENTS_SHOWN],
        "pinned_announcement": pinned_announcement(announcements),
        "new_announcement_count": new_announcement_count(announcements, now),
        "members_preview": members_preview(club, viewer),
        "manage": flags,
        "manage_sections": manage_sections(flags),
        "manage_events": (
            manage_events(club, now) if flags["any"] and flags["can_post_events"] else None
        ),
        "role_note": role_note(flags) if flags["any"] else "",
        "hidden_note": hidden_note(flags) if flags["any"] else None,
    }

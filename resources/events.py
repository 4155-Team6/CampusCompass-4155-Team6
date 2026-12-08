"""Event registration logic (Phase 7 Tasks 3-8, and Phase 14's club-less
study sessions, Group A).

``EventRegistration`` is unique on ``(user, event)`` (see the model's
docstring), so every status change here updates that same row rather than
creating a new one — there is no other way to "re-register" after
unregistering.

Every function that reads-then-writes registration counts locks the
``Event`` row first (``select_for_update``), the same race-prevention
pattern ``resources/clubs.py`` already uses for club succession (BUG-12):
two students registering for the last seat at the same moment must not
both succeed.

``user_can_manage_event`` gates every event-management action here (cancel,
remove/admit an attendee, reactivate): a club event still goes through
``clubs.user_can_post_events`` unchanged, but a club-less study session has
no officer role to check, so its host (``Event.created_by``) may always
manage their own session, full stop (Phase 14 Task 2, owner decision — see
``docs/pipeline/group-a/07-phase14-group-a-plan.md`` section 4). This
replaces four previously-direct calls to ``user_can_post_events``.

A study session (``Event.club is None``) is visible and joinable per
``Event.visibility``: ``open`` to anyone, ``friends_only`` to its host and
the host's accepted friends (``resources.friends.are_friends`` /
``friend_ids_of``). A stranger who guesses the URL still 404s through
``visible_events_for``. Near Me applies a small friend-registered bonus
in ``resources.ranking`` when a friend is checked in to an upcoming
session at that resource's building.

``resources/clubs.py`` calls back into this module from
``leave_club``/``remove_member`` (task 6's cancel-on-departure, task 7's
archive-on-departure) via a *local* import inside those functions, not a
top-of-file one — importing ``resources.clubs`` here at the top and
``resources.events`` there at the top would be a circular import; only one
side needs to defer.
"""

from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, Value
from django.db.models.functions import Lower, Replace
from django.urls import reverse
from django.utils import timezone

from resources import activity, event_emails
from resources.bans import active_ban
from resources.clubs import user_can_post_events
from resources.friends import are_friends, friend_ids_of
from resources.models import (
    Club,
    ClubMembership,
    Event,
    EventRegistration,
    RoomBooking,
    StudyRoom,
)
from resources.notifications import notify

EVENT_NOT_ACCEPTING_REGISTRATIONS = "This event is no longer open for registration."
EVENT_ALREADY_ENDED = "This event has already ended."
ALREADY_REGISTERED = "You're already registered for this event."
REMOVED_CANNOT_REREGISTER = (
    "You were removed from this event by an organizer and can't register again."
)
MEMBERS_ONLY_EVENT = "This event is only open to club members."
SUSPENDED_CANNOT_REGISTER = "Your account is suspended, so you cannot register for events."
REGISTRATION_FULL = "This event and its waitlist are full. There are no spots available right now."


def waitlisted_message(position: int) -> str:
    """What a person is told when registering put them on the waitlist instead of in a seat."""
    return (
        f"This event is full, so you've been added to the waitlist at #{position}. "
        "We'll let you know if a spot opens."
    )


CANNOT_MANAGE_EVENT = "You can't manage this event."
NOT_REGISTERED = "You're not registered for this event."
EVENT_NOT_ARCHIVED = "Only an archived event can be reactivated."
FRIENDS_ONLY_SESSION = "This session is only open to the host's friends."
INVITE_NOT_A_SESSION = "You can only invite someone to a study session."
INVITE_NOT_A_FRIEND = "You can only invite a friend."
ALREADY_INVITED = "They're already invited or registered."
NO_PENDING_INVITE = "There is no pending invite for this session."
CANNOT_INVITE_SELF = "You cannot invite yourself."

# Phase 14 Task 9: how far ahead of a session's start_time its registrants
# get a reminder notification.
SESSION_REMINDER_LEAD_MINUTES = 30

# Phase 11 task 3: how far back the map shows events that already happened, so
# the map does not fill up with history (map_payload's include_past).
PAST_EVENT_MAP_WINDOW_DAYS = 7

_OPEN_STATUSES = (EventRegistration.Status.REGISTERED, EventRegistration.Status.WAITLISTED)


def _lock_room_of(event: Event) -> None:
    """Take the row lock of the study room an event is held in, if it is held in one. Every change
    to a room session (book, join, leave, promote, move, cancel) locks the room first and the event
    second, always in that order, so a host leaving while someone joins cannot strand the session.
    """
    room_ids = list(
        RoomBooking.objects.filter(event=event, status=RoomBooking.Status.CONFIRMED).values_list(
            "room_id", flat=True
        )
    )
    if room_ids:
        list(StudyRoom.objects.select_for_update().filter(pk__in=room_ids))


def _notify_about(event: Event, **notification) -> None:
    """``notify`` for a message about ``event``. A demo session sends none, even to a real student
    who joined it, and neither does an event that has ended. (Their emails are stopped in
    ``event_emails``.)"""
    if not event.is_demo and event.end_time > timezone.now():
        notify(**notification)


def user_can_manage_event(actor, event: Event) -> bool:
    """Whoever may cancel, edit, reactivate, or manage attendees for this
    event. A club event defers to ``user_can_post_events`` unchanged; a
    club-less study session has no officer role, so its host — and only
    its host — may always manage it.
    """
    if event.club_id is None:
        return (
            actor is not None
            and getattr(actor, "is_authenticated", False)
            and actor.id == event.created_by_id
        )
    return user_can_post_events(actor, event.club)


def _is_active_member(user, club) -> bool:
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    return ClubMembership.objects.filter(
        user=user, club=club, status=ClubMembership.Status.ACTIVE
    ).exists()


def _can_view_friends_only_session(user) -> Q:
    """The ``Q`` for which club-less, friends_only sessions this viewer may
    see: their own, plus any hosted by an accepted friend. Anonymous and
    non-friends get an empty ``Q`` so a friends-only session never leaks.
    """
    if user is not None and getattr(user, "is_authenticated", False):
        # A session held in a booked room passes to the next member when its host leaves. Someone
        # already registered (or invited, or waitlisted) in such a session keeps seeing it even if
        # the new host is not their friend: only NEW joins are checked against the current host's
        # friends. This is only for room sessions. For any other friends-only session, unfriending
        # still takes it away from the person who was in it.
        already_in = EventRegistration.objects.filter(
            user=user,
            status__in=(
                EventRegistration.Status.REGISTERED,
                EventRegistration.Status.WAITLISTED,
                EventRegistration.Status.INVITED,
            ),
            event__room_bookings__status=RoomBooking.Status.CONFIRMED,
        ).values("event_id")
        return Q(created_by=user) | Q(created_by_id__in=friend_ids_of(user)) | Q(pk__in=already_in)
    return Q(pk__in=[])  # anonymous: never the host of anything


def visible_events_for(user):
    """Every event this viewer may see or register for.

    A club event whose club isn't (or is no longer) approved is excluded
    outright — a club can only post events through ``event_create``'s own
    ``visible()`` gate, but Django admin doesn't go through that view, and
    a club's approval can change after an event exists, so this checks the
    club's *current* status rather than trusting how the row got there. A
    ``members_only`` club event is further excluded unless the viewer
    holds an active membership on its club (task 6).

    A club-less study session (``club_id`` is null) is a separate case,
    not a club event with a missing club: an ``open`` session is visible
    to anyone; a ``friends_only`` one to its host and the host's accepted
    friends (Phase 14 Task 4 — see ``_can_view_friends_only_session``).

    Callers decide for themselves whether to also filter by status
    (cancelled/archived) or time window (the map's "coming week").
    """
    session_visible = Q(club__isnull=True) & (
        Q(visibility=Event.Visibility.OPEN) | _can_view_friends_only_session(user)
    )
    if user is not None and getattr(user, "is_authenticated", False):
        member_club_ids = ClubMembership.objects.filter(
            user=user, status=ClubMembership.Status.ACTIVE
        ).values_list("club_id", flat=True)
        club_visible = Q(club__status=Club.Status.APPROVED) & (
            Q(members_only=False) | Q(club_id__in=member_club_ids)
        )
    else:
        club_visible = Q(club__status=Club.Status.APPROVED, members_only=False)
    return Event.objects.filter(club_visible | session_visible).select_related("club", "building")


def past_events_for(user, *, now=None, include_cancelled=False):
    """``visible_events_for(user)`` narrowed to events that have ended.

    Past is purely ``end_time < now`` (strict, the same test
    ``complete_past_events`` uses), independent of ``status``: an event
    that just ended is still ``active``. A query, not a data move — no
    status is written. Both active and archived events qualify (an event
    that already happened stays viewable even if its creator later left),
    and cancelled ones are left out unless ``include_cancelled``. An
    archived event that has *not* ended is not past, so it is in neither
    this nor ``upcoming_events_for``.
    """
    now = now or timezone.now()
    statuses = [Event.Status.ACTIVE, Event.Status.ARCHIVED]
    if include_cancelled:
        statuses.append(Event.Status.CANCELLED)
    return visible_events_for(user).filter(end_time__lt=now, status__in=statuses)


def upcoming_events_for(user, *, now=None):
    """``visible_events_for(user)`` limited to active events that have not
    ended (``end_time >= now``; an event ending exactly now still counts).
    Archived and cancelled events are never upcoming."""
    now = now or timezone.now()
    return visible_events_for(user).filter(status=Event.Status.ACTIVE, end_time__gte=now)


RESOURCE_EVENTS_SHOWN = 10


def upcoming_events_at_resource(user, resource, *, now=None, limit=RESOURCE_EVENTS_SHOWN):
    """The next events held at ``resource`` that ``user`` may see, soonest first
    (Phase 18 task 4): ``upcoming_events_for`` narrowed to ``Event.resource``, so
    the same visibility rules apply (members-only and friends-only events stay
    hidden from people who could not open them). At most ``limit``; a list, so a
    template can loop over it without another query."""
    return list(
        upcoming_events_for(user, now=now)
        .filter(resource=resource)
        .order_by("start_time", "id")[:limit]
    )


# What does not count when course tags are compared: spaces (a tab, a non-breaking space) and every
# kind of dash (hyphen-minus, the Unicode hyphens, figure, en and em dashes, the minus sign).
TAG_SEPARATORS = " \t\u00a0-\u2010\u2011\u2012\u2013\u2014\u2212"
_SEPARATOR_REMOVAL = str.maketrans("", "", TAG_SEPARATORS)


def squash_tag(value) -> str:
    """``value`` lowercased with spaces and dashes removed: the form course tags are compared in
    ("MATH 2214", "math2214", "math-2214" and " Math  2214 " are all ``math2214``). "" for nothing.
    """
    return (value or "").translate(_SEPARATOR_REMOVAL).lower()


def squashed_course_tag():
    """The database side of ``squash_tag``: ``course_tag`` lowercased with the same characters taken
    out, for ``annotate``. Built from ``TAG_SEPARATORS`` so the two sides cannot drift apart."""
    expression = Lower("course_tag")
    for separator in TAG_SEPARATORS:
        expression = Replace(expression, Value(separator), Value(""))
    return expression


def study_sessions_for(
    user,
    *,
    query=None,
    course_tag=None,
    meeting_mode=None,
    building_id=None,
    open_only=False,
    hosted_by_friends=False,
):
    """Every session (``club_id`` is null) this viewer may see, via
    ``visible_events_for``, further filtered for Group B's Study page
    (Phase 14 Task 7) so that view never has to re-derive the visibility
    rule. ``open_only`` means "has an open seat" (capacity not yet
    reached, or no capacity set) — unrelated to ``Event.Visibility.OPEN``,
    which is about who may see the session at all, not whether it still
    has room. ``hosted_by_friends`` keeps only sessions whose host is an
    accepted friend of the viewer.
    """
    sessions = visible_events_for(user).filter(club__isnull=True).select_related("created_by")
    if hosted_by_friends:
        if user is None or not getattr(user, "is_authenticated", False):
            sessions = sessions.none()
        else:
            sessions = sessions.filter(created_by_id__in=friend_ids_of(user))
    query_needle = squash_tag(query)
    needle = squash_tag(course_tag)
    if query_needle or needle:
        sessions = sessions.annotate(course_squashed=squashed_course_tag())
    if query:
        # Case-insensitive "contains" across what a student might type: the title, the
        # description, the course tag and the building's name (Phase 20j). The course tag is also
        # compared without spaces and dashes, so "itsc-4155" finds "ITSC 4155" here too (Phase 20n);
        # a query that is only spaces and dashes has nothing to compare, so it adds no such clause.
        match = (
            Q(title__icontains=query)
            | Q(description__icontains=query)
            | Q(course_tag__icontains=query)
            | Q(building__name__icontains=query)
        )
        if query_needle:
            match |= Q(course_squashed__contains=query_needle)
        sessions = sessions.filter(match)
    if needle:
        # "math", "MATH 22", "math2214" and "math-2214" all find "MATH 2214": compare with spaces,
        # dashes and case removed from both sides, as a contains.
        sessions = sessions.filter(course_squashed__contains=needle)
    if meeting_mode:
        sessions = sessions.filter(meeting_mode=meeting_mode)
    if building_id:
        sessions = sessions.filter(building_id=building_id)
    sessions = list(sessions)
    if open_only:
        # Per-session registered count, not a queryset annotation: the
        # Study page is expected to list a handful of sessions at a time,
        # and this keeps the capacity check identical to every other place
        # in this module that counts registered seats, rather than
        # duplicating that logic as a separate annotated-queryset path.
        sessions = [
            s
            for s in sessions
            if s.capacity is None
            or EventRegistration.objects.filter(
                event=s, status=EventRegistration.Status.REGISTERED
            ).count()
            < s.capacity
        ]
    return sessions


def overlapping_registrations(user, event: Event):
    """This user's other open (registered/waitlisted) registrations whose
    event time overlaps ``event``'s. Read-only — task 4's overlap check is
    a non-blocking warning, so this never raises; the caller decides what
    to do with the result.
    """
    return (
        EventRegistration.objects.filter(
            user=user,
            status__in=_OPEN_STATUSES,
            event__start_time__lt=event.end_time,
            event__end_time__gt=event.start_time,
        )
        .exclude(event=event)
        .select_related("event")
    )


def seat_outcome(capacity, waitlist_cap, registered_count, waitlisted_count) -> str:
    """What a new registration gets: "registered" while a seat is free (or there is no capacity),
    "waitlisted" once capacity is reached and the waitlist has room, else "full". The one place
    this rule lives: ``register_for_event`` decides with it, and so do the Join / Waitlist / full
    buttons on the Study page (``session_action``)."""
    if capacity is None or registered_count < capacity:
        return "registered"
    if waitlisted_count >= waitlist_cap:
        return "full"
    return "waitlisted"


def session_action(event, registration, registered_count, waitlisted_count, *, user_is_host, now):
    """The one action a signed-in viewer gets on a session card, as ``(key, detail)``.

    Keys: "closed" (cancelled or archived), "ended", "host", "leave" (registered), "leave_waitlist"
    (``detail`` is their waitlist position), "invited", "removed" (an organizer removed them),
    "join", "waitlist" (join the waitlist) and "full". It follows ``register_for_event``'s order
    (status, then already ended, then the existing registration) and decides seats with
    ``seat_outcome``, so a button is only shown when pressing it would work.
    """
    if event.status != Event.Status.ACTIVE:
        return "closed", event.status
    if event.end_time <= now:
        return "ended", None
    if user_is_host:
        return "host", None
    if registration is not None:
        status, position = registration
        if status == EventRegistration.Status.REGISTERED:
            return "leave", None
        if status == EventRegistration.Status.WAITLISTED:
            return "leave_waitlist", position
        if status == EventRegistration.Status.INVITED:
            return "invited", None
        if status == EventRegistration.Status.REMOVED_BY_OFFICER:
            return "removed", None
    outcome = seat_outcome(event.capacity, event.waitlist_cap, registered_count, waitlisted_count)
    return {"registered": "join", "waitlisted": "waitlist", "full": "full"}[outcome], None


def register_for_event(*, user, event: Event) -> EventRegistration:
    """Register for an event, moving straight to the waitlist once
    capacity is reached (task 3) and refusing once the waitlist is also
    full. Raises for a members-only event the user isn't an active member
    of (task 6), a past attendee an officer removed (task 5), an event
    that isn't accepting registrations (cancelled/archived/already ended),
    an already-open registration, or (Phase 14) a friends-only study
    session joined by anyone who is not the host or an accepted friend
    of the host.
    """
    if user is not None and active_ban(user) is not None:
        raise ValidationError(SUSPENDED_CANNOT_REGISTER)
    with transaction.atomic():
        _lock_room_of(event)
        event = Event.objects.select_for_update().get(pk=event.pk)
        if event.status != Event.Status.ACTIVE:
            raise ValidationError(EVENT_NOT_ACCEPTING_REGISTRATIONS)
        if event.end_time <= timezone.now():
            raise ValidationError(EVENT_ALREADY_ENDED)
        if event.members_only and not _is_active_member(user, event.club):
            raise ValidationError(MEMBERS_ONLY_EVENT)
        if (
            event.club_id is None
            and event.visibility == Event.Visibility.FRIENDS_ONLY
            and (
                user is None
                or (user.id != event.created_by_id and not are_friends(user, event.created_by))
            )
        ):
            raise ValidationError(FRIENDS_ONLY_SESSION)

        existing = EventRegistration.objects.filter(user=user, event=event).first()
        if existing is not None:
            if existing.status == EventRegistration.Status.REMOVED_BY_OFFICER:
                raise ValidationError(REMOVED_CANNOT_REREGISTER)
            if existing.status in _OPEN_STATUSES:
                raise ValidationError(ALREADY_REGISTERED)
            # cancelled, completed, or invited: falls through and reuses
            # this row — the unique (user, event) constraint allows no
            # other way.

        registered_count = EventRegistration.objects.filter(
            event=event, status=EventRegistration.Status.REGISTERED
        ).count()
        waitlisted_count = 0
        if event.capacity is not None and registered_count >= event.capacity:
            waitlisted_count = EventRegistration.objects.filter(
                event=event, status=EventRegistration.Status.WAITLISTED
            ).count()
        outcome = seat_outcome(
            event.capacity, event.waitlist_cap, registered_count, waitlisted_count
        )
        if outcome == "full":
            raise ValidationError(REGISTRATION_FULL)
        if outcome == "registered":
            status, waitlist_position = EventRegistration.Status.REGISTERED, None
        else:
            status = EventRegistration.Status.WAITLISTED
            waitlist_position = waitlisted_count + 1

        if existing is not None:
            existing.status = status
            existing.waitlist_position = waitlist_position
            existing.save()
            registration = existing
        else:
            registration = EventRegistration.objects.create(
                user=user, event=event, status=status, waitlist_position=waitlist_position
            )
        activity.record(
            event,
            user,
            (
                activity.Kind.JOINED
                if status == EventRegistration.Status.REGISTERED
                else activity.Kind.WAITLISTED
            ),
        )
        return registration


def _promote_next_waitlisted(event: Event) -> None:
    """Moves the first waitlisted registrant into the seat a cancellation
    or removal just freed, notifies them, then closes the gap in the
    remaining waitlist positions. Assumes the caller already holds the
    row lock on ``event``. Nobody moves up once the event has ended.
    """
    if event.end_time <= timezone.now():
        return
    next_up = (
        EventRegistration.objects.filter(event=event, status=EventRegistration.Status.WAITLISTED)
        .order_by("waitlist_position")
        .first()
    )
    if next_up is None:
        return
    next_up.status = EventRegistration.Status.REGISTERED
    next_up.waitlist_position = None
    next_up.save()
    activity.record(event, next_up.user, activity.Kind.JOINED)
    _notify_about(
        event,
        user=next_up.user,
        type="waitlist",
        message=f"You're off the waitlist for {event.title} — you're registered.",
    )
    event_emails.notify_off_waitlist(event, next_up.user)
    _close_waitlist_gaps(event)


def leave_all_open_events(user, *, now=None) -> int:
    """Cancel ``user``'s open (registered or waitlisted) registrations for events that have not
    ended, the way leaving each one would, so a waitlisted person moves up and the event's list is
    right. Used before an account is deleted. Returns how many were cancelled."""
    now = now or timezone.now()
    cancelled = 0
    open_registrations = EventRegistration.objects.filter(
        user=user,
        status__in=_OPEN_STATUSES,
        event__status=Event.Status.ACTIVE,
        event__end_time__gt=now,
    ).select_related("event")
    for registration in open_registrations:
        try:
            unregister_from_event(user=user, event=registration.event)
        except ValidationError:
            continue  # already gone: another request got there first
        cancelled += 1
    return cancelled


def promote_waitlist_after_leave(event: Event) -> None:
    """For ``rooms.host_leaves``: a seat was freed, so the first waitlisted person moves in. The
    caller holds the room and event locks."""
    _promote_next_waitlisted(event)


def _close_waitlist_gaps(event: Event) -> None:
    """Renumbers the waitlist 1, 2, 3 … so "first in line" is always position 1."""
    still_waitlisted = EventRegistration.objects.filter(
        event=event, status=EventRegistration.Status.WAITLISTED
    ).order_by("waitlist_position")
    for position, registration in enumerate(still_waitlisted, start=1):
        if registration.waitlist_position != position:
            registration.waitlist_position = position
            registration.save(update_fields=["waitlist_position"])


def unregister_from_event(*, user, event: Event) -> EventRegistration:
    """Cancels the user's own registration. Freeing a registered seat
    promotes the first waitlisted registrant into it (task 3).

    The host of a study session held in a room is different: leaving hands the session to the
    next member (or frees the room if nobody is left), which ``rooms.host_leaves`` does.
    """
    hosted = RoomBooking.objects.filter(
        event=event, user=user, status=RoomBooking.Status.CONFIRMED
    ).first()
    if hosted is not None:
        from resources import rooms  # rooms imports this module at the top, so only one side defers

        registration = EventRegistration.objects.filter(user=user, event=event).first()
        if registration is None or registration.status not in _OPEN_STATUSES:
            raise ValidationError(NOT_REGISTERED)
        rooms.host_leaves(hosted, user)
        registration.refresh_from_db()
        return registration
    with transaction.atomic():
        _lock_room_of(event)
        event = Event.objects.select_for_update().get(pk=event.pk)
        registration = EventRegistration.objects.filter(user=user, event=event).first()
        if registration is None or registration.status not in _OPEN_STATUSES:
            raise ValidationError(NOT_REGISTERED)
        was_registered = registration.status == EventRegistration.Status.REGISTERED
        registration.status = EventRegistration.Status.CANCELLED
        registration.waitlist_position = None
        registration.save()
        if event.end_time > timezone.now():  # the host is not told about a past event
            activity.record(event, user, activity.Kind.LEFT)
        if was_registered:
            _promote_next_waitlisted(event)
        else:
            _close_waitlist_gaps(event)  # a waitlisted person left: the ones behind move up
        return registration


def officer_remove_attendee(*, actor, event: Event, user) -> EventRegistration:
    """An officer (or, for a club-less session, its host) removes an
    attendee; they can't register again for this event afterward (task 5).

    Notifies the removed user (Phase 14 Task 9) — a deliberate, additive
    change that now also applies to a club event's removals, not just a
    session's: nothing previously notified a removed club-event attendee,
    and nothing in Phase 7's acceptance criteria forbids adding that
    (``docs/pipeline/group-a/07-phase14-group-a-plan.md`` section 4).
    """
    if not user_can_manage_event(actor, event):
        raise ValidationError(CANNOT_MANAGE_EVENT)
    with transaction.atomic():
        _lock_room_of(event)
        event = Event.objects.select_for_update().get(pk=event.pk)
        registration = EventRegistration.objects.filter(user=user, event=event).first()
        if registration is None or registration.status not in _OPEN_STATUSES:
            raise ValidationError(NOT_REGISTERED)
        was_registered = registration.status == EventRegistration.Status.REGISTERED
        registration.status = EventRegistration.Status.REMOVED_BY_OFFICER
        registration.waitlist_position = None
        registration.save()
        if was_registered:
            _promote_next_waitlisted(event)
        else:
            _close_waitlist_gaps(event)  # a waitlisted person left: the ones behind move up
        _notify_about(
            event,
            user=user,
            type="event_removed",
            message=f"You were removed from {event.title}.",
        )
        event_emails.notify_removed(event, user)
        return registration


def admit_past_capacity(*, actor, event: Event, user) -> EventRegistration:
    """An officer forces ``user`` into a registered seat even over
    capacity (task 3's "officers may admit someone past the cap").
    Notifies them the same way a waitlist promotion does — this is the
    other path onto the register, besides a seat opening up naturally.
    """
    if not user_can_manage_event(actor, event):
        raise ValidationError(CANNOT_MANAGE_EVENT)
    with transaction.atomic():
        _lock_room_of(event)
        event = Event.objects.select_for_update().get(pk=event.pk)
        if event.end_time <= timezone.now():
            raise ValidationError(EVENT_ALREADY_ENDED)
        if event.members_only and not _is_active_member(user, event.club):
            raise ValidationError(MEMBERS_ONLY_EVENT)
        registration = EventRegistration.objects.filter(user=user, event=event).first()
        if (
            registration is not None
            and registration.status == EventRegistration.Status.REMOVED_BY_OFFICER
        ):
            raise ValidationError(REMOVED_CANNOT_REREGISTER)
        if registration is None:
            registration = EventRegistration(user=user, event=event)
        was_waitlisted = registration.status == EventRegistration.Status.WAITLISTED
        registration.status = EventRegistration.Status.REGISTERED
        registration.waitlist_position = None
        registration.save()
        activity.record(event, user, activity.Kind.JOINED)
        if was_waitlisted:
            _close_waitlist_gaps(event)  # the people behind them each move up one place
        _notify_about(
            event,
            user=user,
            type="waitlist",
            message=f"You were registered for {event.title} by an organizer.",
        )
        if was_waitlisted:
            event_emails.notify_off_waitlist(event, user, by_organizer=True)
        return registration


def cancel_event(*, actor, event: Event) -> Event:
    """Cancels the event and notifies every open registrant (task 7)."""
    if not user_can_manage_event(actor, event):
        raise ValidationError(CANNOT_MANAGE_EVENT)
    return cancel_event_as_system(event)


def cancel_event_as_system(event: Event, because: str = "") -> Event:
    """Cancels the event and notifies every open registrant, without checking who asks: for a
    cancellation that is not a person's choice, such as the study room it was held in being
    cancelled. ``because`` ends the in-app message, for example "because its room was cancelled".
    """
    with transaction.atomic():
        _lock_room_of(event)
        event = Event.objects.select_for_update().get(pk=event.pk)
        event.status = Event.Status.CANCELLED
        event.save(update_fields=["status"])
        # A session held in a study room takes the booking with it: the slot is free at once.
        RoomBooking.objects.filter(event=event, status=RoomBooking.Status.CONFIRMED).update(
            status=RoomBooking.Status.CANCELLED
        )
        registrants = EventRegistration.objects.filter(
            event=event, status__in=_OPEN_STATUSES
        ).select_related("user")
        place = event.club.name if event.club_id else "study session"
        for registration in registrants:
            _notify_about(
                event,
                user=registration.user,
                type="event_cancelled",
                message=f"{event.title} ({place}) was cancelled{because}.",
            )
        event_emails.notify_event_cancelled(event, [r.user_id for r in registrants])
        return event


def reactivate_event(*, actor, event: Event) -> Event:
    """Makes an archived event active again — task 7's "until someone
    with authority reactivates them." Any current officer, not
    necessarily the one who created it: they may be the one who departed.
    """
    if not user_can_manage_event(actor, event):
        raise ValidationError(CANNOT_MANAGE_EVENT)
    if event.status != Event.Status.ARCHIVED:
        raise ValidationError(EVENT_NOT_ARCHIVED)
    event.status = Event.Status.ACTIVE
    event.save(update_fields=["status"])
    return event


def complete_past_events() -> int:
    """Flips ``registered`` to ``completed`` for every registration whose
    event has ended (task 8). Returns how many rows changed. A bulk
    update, no row locking: this is a one-way time-based transition, never
    racing a capacity decision. No scheduler runs this automatically in
    this project (checked: no existing cron/periodic-task pattern) — it's
    exposed as the ``complete_past_events`` management command for a real
    deploy's scheduler, and called opportunistically from the "my events"
    view so the status reads correctly without one.
    """
    return EventRegistration.objects.filter(
        status=EventRegistration.Status.REGISTERED,
        event__end_time__lt=timezone.now(),
    ).update(status=EventRegistration.Status.COMPLETED)


def send_session_reminders() -> int:
    """Notifies every student with an open registration (registered or
    waitlisted — a waitlisted student still wants the heads-up) for a
    club-less session starting within ``SESSION_REMINDER_LEAD_MINUTES``,
    who hasn't already gotten one for it. Marks
    ``EventRegistration.reminder_sent`` so a repeat run never
    double-notifies. Returns how many reminders were sent.

    Bulk read, no row locking — like ``complete_past_events``, this is a
    one-way flag flip that never races a capacity decision. No scheduler
    runs this automatically in this project (the same gap
    ``complete_past_events`` already has — see its own docstring); exposed
    as the ``send_session_reminders`` management command for a real
    deploy's scheduler (Group E's territory, not resolved here).
    """
    now = timezone.now()
    soon = now + timedelta(minutes=SESSION_REMINDER_LEAD_MINUTES)
    due = EventRegistration.objects.filter(
        status__in=_OPEN_STATUSES,
        reminder_sent=False,
        event__club__isnull=True,
        event__is_demo=False,
        event__status=Event.Status.ACTIVE,
        event__start_time__gte=now,
        event__start_time__lte=soon,
    ).select_related("event", "user")
    count = 0
    for registration in due:
        notify(
            user=registration.user,
            type="session_reminder",
            message=(
                f"{registration.event.title} starts in " f"{SESSION_REMINDER_LEAD_MINUTES} minutes."
            ),
        )
        count += 1
    due.update(reminder_sent=True)
    return count


def session_counts_for_building(building) -> dict:
    """``{"studying_now": int, "coming_up": int}`` — open (``registered``)
    registrations for active, club-less sessions at this building. "Studying
    now" is a session currently in progress (``start_time <= now <
    end_time``); "coming up" is one that hasn't started yet. A session that
    has already ended counts toward neither. Aggregate counts only — no
    names; ``studying_friends_at_building`` is the names-reveal half for a
    signed-in viewer. Phase 16's bookable study rooms would add to
    "studying now" too, once that model exists — it doesn't yet.
    """
    now = timezone.now()
    registered = EventRegistration.objects.filter(
        status=EventRegistration.Status.REGISTERED,
        event__club__isnull=True,
        event__status=Event.Status.ACTIVE,
        event__building=building,
    ).select_related("event")
    studying_now = sum(1 for r in registered if r.event.start_time <= now < r.event.end_time)
    coming_up = sum(1 for r in registered if r.event.start_time > now)
    return {"studying_now": studying_now, "coming_up": coming_up}


def visible_checked_in_attendees(viewer, event: Event):
    """Registrations (status=registered) for ``event`` whose user the
    viewer may see by name: themselves, or a friend — and only once the
    viewer has their own registered row for this same event. Returns an
    empty queryset for a viewer with no registration, regardless of who
    else is registered.
    """
    registered = EventRegistration.objects.filter(
        event=event, status=EventRegistration.Status.REGISTERED
    ).select_related("user", "user__profile_details")
    if viewer is None or not getattr(viewer, "is_authenticated", False):
        return registered.none()
    if not registered.filter(user=viewer).exists():
        return registered.none()
    return registered.filter(Q(user=viewer) | Q(user_id__in=friend_ids_of(viewer)))


def studying_friends_at_building(viewer, building):
    """Friends of ``viewer`` currently checked in (registered, session in
    progress) at this building. Names only — the aggregate counts in
    ``session_counts_for_building`` already cover the non-friend total.
    """
    if viewer is None or not getattr(viewer, "is_authenticated", False):
        return EventRegistration.objects.none()
    now = timezone.now()
    return EventRegistration.objects.filter(
        user_id__in=friend_ids_of(viewer),
        status=EventRegistration.Status.REGISTERED,
        event__club__isnull=True,
        event__status=Event.Status.ACTIVE,
        event__building=building,
        event__start_time__lte=now,
        event__end_time__gt=now,
    ).select_related("user", "event")


def friends_studying_now(friend_ids) -> dict:
    """``{user_id: Event}`` for each of ``friend_ids`` who is checked in to a study session in
    progress right now (registered, active, club-less; the same rule as
    ``studying_friends_at_building``, across every building). A friend in two sessions at once maps
    to the one that ends first. Used by the Friends page for its "Studying now" group."""
    now = timezone.now()
    rows = (
        EventRegistration.objects.filter(
            user_id__in=list(friend_ids),
            status=EventRegistration.Status.REGISTERED,
            event__club__isnull=True,
            event__status=Event.Status.ACTIVE,
            event__start_time__lte=now,
            event__end_time__gt=now,
        )
        .select_related("event", "event__building")
        .order_by("-event__end_time")  # the last write wins below, so the soonest end sticks
    )
    return {row.user_id: row.event for row in rows}


def _notify_session_invite(actor, event: Event, user) -> None:
    notify(
        user=user,
        type="session_invite",
        message=f"{actor.username} invited you to {event.title}.",
        link_url=reverse("event_detail", args=[event.pk]),
    )


def invite_to_session(*, actor, event: Event, user) -> EventRegistration:
    """The host invites an accepted friend to a club-less session.

    Reuses a cancelled/completed row the same way ``register_for_event``
    does. Does not consume a seat until the friend accepts.
    """
    if event.club_id is not None:
        raise ValidationError(INVITE_NOT_A_SESSION)
    if not user_can_manage_event(actor, event):
        raise ValidationError(CANNOT_MANAGE_EVENT)
    if user is None or getattr(user, "pk", None) == actor.pk:
        raise ValidationError(CANNOT_INVITE_SELF)
    if not are_friends(actor, user):
        raise ValidationError(INVITE_NOT_A_FRIEND)
    if event.status != Event.Status.ACTIVE:
        raise ValidationError(EVENT_NOT_ACCEPTING_REGISTRATIONS)
    if event.end_time <= timezone.now():
        raise ValidationError(EVENT_ALREADY_ENDED)

    existing = EventRegistration.objects.filter(user=user, event=event).first()
    if existing is not None:
        if existing.status == EventRegistration.Status.REMOVED_BY_OFFICER:
            raise ValidationError(REMOVED_CANNOT_REREGISTER)
        if existing.status in (
            EventRegistration.Status.REGISTERED,
            EventRegistration.Status.WAITLISTED,
            EventRegistration.Status.INVITED,
        ):
            raise ValidationError(ALREADY_INVITED)
        existing.status = EventRegistration.Status.INVITED
        existing.waitlist_position = None
        existing.save()
        _notify_session_invite(actor, event, user)
        return existing

    row = EventRegistration.objects.create(
        user=user, event=event, status=EventRegistration.Status.INVITED
    )
    _notify_session_invite(actor, event, user)
    return row


def accept_session_invite(*, actor, event: Event) -> EventRegistration:
    """The invited student accepts and is registered (or waitlisted)."""
    existing = EventRegistration.objects.filter(user=actor, event=event).first()
    if existing is None or existing.status != EventRegistration.Status.INVITED:
        raise ValidationError(NO_PENDING_INVITE)
    return register_for_event(user=actor, event=event)


def decline_session_invite(*, actor, event: Event) -> EventRegistration:
    """The invited student declines. The host can invite them again later."""
    existing = EventRegistration.objects.filter(user=actor, event=event).first()
    if existing is None or existing.status != EventRegistration.Status.INVITED:
        raise ValidationError(NO_PENDING_INVITE)
    existing.status = EventRegistration.Status.CANCELLED
    existing.waitlist_position = None
    existing.save()
    return existing


def cancel_members_only_registrations_on_departure(user, club) -> None:
    """When a member leaves (or is removed from) a club, their open
    registrations for that club's members-only events are cancelled, not
    deleted (task 6). Freeing a registered seat promotes the next
    waitlisted registrant, same as a voluntary unregister.
    """
    affected = EventRegistration.objects.filter(
        user=user,
        event__club=club,
        event__members_only=True,
        status__in=_OPEN_STATUSES,
    ).select_related("event")
    for registration in affected:
        event = Event.objects.select_for_update().get(pk=registration.event_id)
        was_registered = registration.status == EventRegistration.Status.REGISTERED
        registration.status = EventRegistration.Status.CANCELLED
        registration.waitlist_position = None
        registration.save()
        activity.record(event, user, activity.Kind.LEFT)
        if was_registered:
            _promote_next_waitlisted(event)
        else:
            _close_waitlist_gaps(event)  # a waitlisted person left: the ones behind move up


def archive_events_created_by(user, club) -> None:
    """Active events this user created for this club archive when they
    depart (task 7) — data intact, reactivable by any current officer.
    """
    Event.objects.filter(club=club, created_by=user, status=Event.Status.ACTIVE).update(
        status=Event.Status.ARCHIVED, modified_at=Event.modified_bump()
    )


SUGGESTIONS_MAX = 8


def _listable_sessions(user, *, now=None):
    """The club-less sessions this viewer could be shown on the Study page right now: whatever
    ``visible_events_for`` lets them see (a friends-only session stays hidden from a stranger),
    not archived and not over. Suggestions and the course list are built only from these, so
    neither can name a session the page would not show."""
    now = now or timezone.now()
    return (
        visible_events_for(user)
        .filter(club__isnull=True, end_time__gte=now)
        .exclude(status=Event.Status.ARCHIVED)
    )


STUDY_TAGS_MAX = 30


def study_course_tags(user, *, now=None, limit=STUDY_TAGS_MAX) -> list:
    """The course tags of the upcoming sessions ``user`` can see, for the datalist on the Study
    page's course field and the Host-a-session form (Phase 20n): at most ``limit``, taken from the
    soonest sessions first, each once however it is spelled ("ITSC 4155", "itsc4155" and "ITSC-4155"
    are one; the first spelling in time order wins), then sorted by name."""
    chosen = {}
    tags = (
        _listable_sessions(user, now=now)
        .exclude(course_tag="")
        .order_by("start_time", "id")
        .values_list("course_tag", flat=True)
    )
    for tag in tags.iterator():
        key = squash_tag(tag)
        if key and key not in chosen:
            chosen[key] = tag
            if len(chosen) == limit:
                break
    return sorted(chosen.values(), key=lambda tag: (tag.lower(), tag))


def study_suggestions(user, query, *, limit=SUGGESTIONS_MAX, now=None) -> list:
    """Up to ``limit`` suggestions for the Study search box: ``[{"kind", "text"}]`` for course
    tags, then buildings, then session titles that contain ``query`` (a course tag ignoring spaces
    and case), drawn only from the sessions ``user`` can see. Three queries. Nothing for an empty
    query."""
    query = (query or "").strip()
    if not query:
        return []
    sessions = _listable_sessions(user, now=now)
    needle = squash_tag(query)
    # A query that is only spaces and dashes has nothing to compare, so it suggests no course.
    courses = (
        sessions.exclude(course_tag="")
        .annotate(course_squashed=squashed_course_tag())
        .filter(course_squashed__contains=needle)
        .values_list("course_tag", flat=True)
        if needle
        else []
    )
    buildings = sessions.filter(building__name__icontains=query).values_list(
        "building__name", flat=True
    )
    titles = sessions.filter(title__icontains=query).values_list("title", flat=True)
    found, seen = [], set()
    for kind, texts in (("course", courses), ("building", buildings), ("title", titles)):
        for text in sorted(set(texts), key=lambda text: (text.lower(), text)):
            key = (kind, squash_tag(text) if kind == "course" else text.lower())
            if key not in seen:
                seen.add(key)
                found.append({"kind": kind, "text": text})
    return found[:limit]

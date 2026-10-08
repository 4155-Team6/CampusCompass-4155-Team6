"""Event registration logic (Phase 7 Tasks 3-8, Group A).

``EventRegistration`` is unique on ``(user, event)`` (see the model's
docstring), so every status change here updates that same row rather than
creating a new one — there is no other way to "re-register" after
unregistering.

Every function that reads-then-writes registration counts locks the
``Event`` row first (``select_for_update``), the same race-prevention
pattern ``resources/clubs.py`` already uses for club succession (BUG-12):
two students registering for the last seat at the same moment must not
both succeed.

``user_can_post_events`` (``resources/clubs.py``) gates every
event-management action here (cancel, remove/admit an attendee, reactivate)
— an owner decision made when this module was planned: no new permission
field, reusing the flag the plan already named for the creation form (task
11). ``resources/clubs.py`` calls back into this module from
``leave_club``/``remove_member`` (task 6's cancel-on-departure, task 7's
archive-on-departure) via a *local* import inside those functions, not a
top-of-file one — importing ``resources.clubs`` here at the top and
``resources.events`` there at the top would be a circular import; only one
side needs to defer.
"""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from resources.clubs import user_can_post_events
from resources.models import Club, ClubMembership, Event, EventRegistration
from resources.notifications import notify

EVENT_NOT_ACCEPTING_REGISTRATIONS = "This event is no longer open for registration."
EVENT_ALREADY_ENDED = "This event has already ended."
ALREADY_REGISTERED = "You're already registered for this event."
REMOVED_CANNOT_REREGISTER = (
    "You were removed from this event by an organizer and can't register again."
)
MEMBERS_ONLY_EVENT = "This event is only open to club members."
REGISTRATION_FULL = "This event and its waitlist are full."
CANNOT_MANAGE_EVENT = "You can't manage this event."
NOT_REGISTERED = "You're not registered for this event."
EVENT_NOT_ARCHIVED = "Only an archived event can be reactivated."

_OPEN_STATUSES = (EventRegistration.Status.REGISTERED, EventRegistration.Status.WAITLISTED)


def _is_active_member(user, club) -> bool:
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    return ClubMembership.objects.filter(
        user=user, club=club, status=ClubMembership.Status.ACTIVE
    ).exists()


def visible_events_for(user):
    """Every event this viewer may see or register for: an event whose
    club isn't (or is no longer) approved is excluded outright — a club
    can only post events through ``event_create``'s own ``visible()``
    gate, but Django admin doesn't go through that view, and a club's
    approval can change after an event exists, so this checks the club's
    *current* status rather than trusting how the row got there. A
    ``members_only`` event is further excluded unless the viewer holds an
    active membership on its club (task 6). Callers decide for themselves
    whether to also filter by status (cancelled/archived) or time window
    (the map's "coming week").
    """
    events = Event.objects.filter(club__status=Club.Status.APPROVED).select_related(
        "club", "building"
    )
    if user is not None and getattr(user, "is_authenticated", False):
        member_club_ids = ClubMembership.objects.filter(
            user=user, status=ClubMembership.Status.ACTIVE
        ).values_list("club_id", flat=True)
        return events.filter(Q(members_only=False) | Q(club_id__in=member_club_ids))
    return events.filter(members_only=False)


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


def register_for_event(*, user, event: Event) -> EventRegistration:
    """Register for an event, moving straight to the waitlist once
    capacity is reached (task 3) and refusing once the waitlist is also
    full. Raises for a members-only event the user isn't an active member
    of (task 6), a past attendee an officer removed (task 5), an event
    that isn't accepting registrations (cancelled/archived/already ended),
    or an already-open registration.
    """
    with transaction.atomic():
        event = Event.objects.select_for_update().get(pk=event.pk)
        if event.status != Event.Status.ACTIVE:
            raise ValidationError(EVENT_NOT_ACCEPTING_REGISTRATIONS)
        if event.end_time <= timezone.now():
            raise ValidationError(EVENT_ALREADY_ENDED)
        if event.members_only and not _is_active_member(user, event.club):
            raise ValidationError(MEMBERS_ONLY_EVENT)

        existing = EventRegistration.objects.filter(user=user, event=event).first()
        if existing is not None:
            if existing.status == EventRegistration.Status.REMOVED_BY_OFFICER:
                raise ValidationError(REMOVED_CANNOT_REREGISTER)
            if existing.status in _OPEN_STATUSES:
                raise ValidationError(ALREADY_REGISTERED)
            # cancelled or completed: falls through and reuses this row —
            # the unique (user, event) constraint allows no other way.

        registered_count = EventRegistration.objects.filter(
            event=event, status=EventRegistration.Status.REGISTERED
        ).count()
        if event.capacity is None or registered_count < event.capacity:
            status, waitlist_position = EventRegistration.Status.REGISTERED, None
        else:
            waitlisted_count = EventRegistration.objects.filter(
                event=event, status=EventRegistration.Status.WAITLISTED
            ).count()
            if waitlisted_count >= event.waitlist_cap:
                raise ValidationError(REGISTRATION_FULL)
            status = EventRegistration.Status.WAITLISTED
            waitlist_position = waitlisted_count + 1

        if existing is not None:
            existing.status = status
            existing.waitlist_position = waitlist_position
            existing.save()
            return existing
        return EventRegistration.objects.create(
            user=user, event=event, status=status, waitlist_position=waitlist_position
        )


def _promote_next_waitlisted(event: Event) -> None:
    """Moves the first waitlisted registrant into the seat a cancellation
    or removal just freed, notifies them, then closes the gap in the
    remaining waitlist positions. Assumes the caller already holds the
    row lock on ``event``.
    """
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
    notify(
        user=next_up.user,
        type="waitlist",
        message=f"You're off the waitlist for {event.title} — you're registered.",
    )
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
    """
    with transaction.atomic():
        event = Event.objects.select_for_update().get(pk=event.pk)
        registration = EventRegistration.objects.filter(user=user, event=event).first()
        if registration is None or registration.status not in _OPEN_STATUSES:
            raise ValidationError(NOT_REGISTERED)
        was_registered = registration.status == EventRegistration.Status.REGISTERED
        registration.status = EventRegistration.Status.CANCELLED
        registration.waitlist_position = None
        registration.save()
        if was_registered:
            _promote_next_waitlisted(event)
        return registration


def officer_remove_attendee(*, actor, event: Event, user) -> EventRegistration:
    """An officer removes an attendee; they can't register again for this
    event afterward (task 5).
    """
    if not user_can_post_events(actor, event.club):
        raise ValidationError(CANNOT_MANAGE_EVENT)
    with transaction.atomic():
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
        return registration


def admit_past_capacity(*, actor, event: Event, user) -> EventRegistration:
    """An officer forces ``user`` into a registered seat even over
    capacity (task 3's "officers may admit someone past the cap").
    Notifies them the same way a waitlist promotion does — this is the
    other path onto the register, besides a seat opening up naturally.
    """
    if not user_can_post_events(actor, event.club):
        raise ValidationError(CANNOT_MANAGE_EVENT)
    with transaction.atomic():
        event = Event.objects.select_for_update().get(pk=event.pk)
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
        registration.status = EventRegistration.Status.REGISTERED
        registration.waitlist_position = None
        registration.save()
        notify(
            user=user,
            type="waitlist",
            message=f"You were registered for {event.title} by an organizer.",
        )
        return registration


def cancel_event(*, actor, event: Event) -> Event:
    """Cancels the event and notifies every open registrant (task 7)."""
    if not user_can_post_events(actor, event.club):
        raise ValidationError(CANNOT_MANAGE_EVENT)
    with transaction.atomic():
        event = Event.objects.select_for_update().get(pk=event.pk)
        event.status = Event.Status.CANCELLED
        event.save(update_fields=["status"])
        registrants = EventRegistration.objects.filter(
            event=event, status__in=_OPEN_STATUSES
        ).select_related("user")
        for registration in registrants:
            notify(
                user=registration.user,
                type="event_cancelled",
                message=f"{event.title} ({event.club.name}) was cancelled.",
            )
        return event


def reactivate_event(*, actor, event: Event) -> Event:
    """Makes an archived event active again — task 7's "until someone
    with authority reactivates them." Any current officer, not
    necessarily the one who created it: they may be the one who departed.
    """
    if not user_can_post_events(actor, event.club):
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
        if was_registered:
            _promote_next_waitlisted(event)


def archive_events_created_by(user, club) -> None:
    """Active events this user created for this club archive when they
    depart (task 7) — data intact, reactivable by any current officer.
    """
    Event.objects.filter(club=club, created_by=user, status=Event.Status.ACTIVE).update(
        status=Event.Status.ARCHIVED
    )

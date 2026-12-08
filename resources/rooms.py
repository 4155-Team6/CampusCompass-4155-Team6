"""Booking study rooms (Phase 16): which 30-minute slots a room has, and the rules for taking one.

Domain logic only, no request or template imports. The limits are in ``room_rules``.

Students never choose their own hours. A day's slots run from the building's opening to its
closing time (``access.open_intervals``), in 30-minute steps counted in real elapsed time, so a
daylight-saving day has one slot fewer or more than its wall-clock hours suggest. Hours past
midnight belong to the day they started on. A building whose hours cannot be found gets
placeholder hours, and the slot day says so (``SlotDay.placeholder``).

Two bookings of one room can never overlap: the database refuses the second (the exclusion
constraint on ``RoomBooking``), and ``book_room`` turns that refusal into the "just taken"
message, so two requests arriving together cannot both succeed.
"""

from datetime import UTC, date, datetime, time, timedelta
from typing import NamedTuple

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone

from resources import activity, event_emails, events
from resources.access import CAMPUS_TIME_ZONE, access_snapshot, open_intervals
from resources.bans import active_ban
from resources.friends import friend_ids_of
from resources.models import (
    Building,
    Event,
    EventRegistration,
    RoomBlock,
    RoomBooking,
    StudyRoom,
)
from resources.notifications import notify
from resources.room_rules import (
    ROOM_MAX_ACTIVE_BOOKINGS,
    ROOM_MAX_ADVANCE_DAYS,
    ROOM_MAX_SLOTS,
    ROOM_PLACEHOLDER_CLOSE,
    ROOM_PLACEHOLDER_OPEN,
    ROOM_REMINDER_LEAD_MINUTES,
    ROOM_SESSION_TITLE_MAX,
    ROOM_SLOT_MINUTES,
)

SLOT_LENGTH = timedelta(minutes=ROOM_SLOT_MINUTES)

SUSPENDED_CANNOT_BOOK = "Your account is suspended, so you cannot book a room."
BAD_SLOT_COUNT = f"Book one or two {ROOM_SLOT_MINUTES}-minute slots."
ROOM_NOT_AVAILABLE = "This room is not open for booking."
SLOT_IN_THE_PAST = "That time has already started. Pick a later slot."
SLOT_TOO_FAR_AHEAD = f"You can book up to {ROOM_MAX_ADVANCE_DAYS} days ahead."
NOT_A_SLOT = "That is not one of the room's time slots. Pick a slot from the list."
RUNS_PAST_CLOSING = "That booking would run past closing time. Pick an earlier slot."
SLOT_BLOCKED = "The room is not available then. Pick another slot."
SLOT_TAKEN = "That slot was just taken. Pick another slot."
TOO_MANY_BOOKINGS = (
    f"You already have {ROOM_MAX_ACTIVE_BOOKINGS} upcoming room bookings. "
    "Cancel one to book another."
)
CANNOT_CANCEL_BOOKING = "You can't cancel this booking."
BOOKING_NOT_CONFIRMED = "This booking is already cancelled."
BOOKING_ALREADY_ENDED = "This booking has already ended."
NOT_YOUR_BOOKING = "Only the person who booked the room can start a session there."
NOT_YOUR_SESSION = "You can only put your own study session in a room."
BOOKING_NOT_ACTIVE = "This booking is cancelled or has ended."
BOOKING_HAS_SESSION = "This booking already has a study session."
SESSION_HAS_ROOM = "This session already has a room."
SESSION_NOT_ACTIVE = "Only an active study session can be put in a room."
SESSION_OUTSIDE_BOOKING = "The session has to fit inside the time you booked the room for."
TITLE_TOO_LONG = f"Keep the session title to {ROOM_SESSION_TITLE_MAX} characters or fewer."
TOO_LONG_A_RUN = (
    f"You can hold at most {ROOM_MAX_SLOTS} slots in a row ({ROOM_MAX_SLOTS * ROOM_SLOT_MINUTES} "
    "minutes). That booking would join your other booking and make a longer stretch. "
    "Pick a time with a gap."
)
ALREADY_HOSTING_THEN = (
    "You are already hosting a room at that time. Cancel it first or pick another time."
)
CANNOT_MOVE_BOOKING = "Only the person hosting a booking can move it."
MOVE_SLOT_TAKEN = (
    "That slot was just taken, so your booking has not moved. You still have your original slot."
)
MOVE_SAME_PLACE = "Your booking is already there."
MOVE_ROOM_TOO_SMALL = "That room is too small for the people who have joined your session."
STAFF_CANCEL_NEEDS_REASON = "Say why you are cancelling, so the student can be told."

OVERLAP_CONSTRAINT = "roombooking_no_overlap"


class Slot(NamedTuple):
    start: datetime
    end: datetime


class SlotDay(NamedTuple):
    """The slots a building offers for one local date. ``placeholder`` is True when they come from
    placeholder hours because the building's real hours are unknown."""

    day: date
    slots: list
    placeholder: bool


class SlotState:
    FREE = "free"
    TAKEN = "taken"
    BLOCKED = "blocked"
    PAST = "past"
    MINE = "mine"  # a booking the viewer hosts
    JOINED = "joined"  # a session in this slot that the viewer is in


class SessionInfo(NamedTuple):
    """The study session held in a booked slot, as one viewer may see it. Built only for a viewer
    who is allowed to see the session; a friends-only session is just "Taken" to everyone else."""

    event_id: int
    booking_id: int
    title: str
    start: datetime
    end: datetime
    registered: int
    capacity: int | None
    hosting: bool
    joined: bool
    joinable: bool
    full: bool


class SlotStatus(NamedTuple):
    start: datetime
    end: datetime
    state: str
    session: SessionInfo | None = None
    booking_id: int | None = None  # set on the viewer's own slots, for Move and Cancel


class RoomAvailability(NamedTuple):
    room: StudyRoom
    slots: list
    sessions: tuple = ()  # the sessions in this room that day the viewer may see, soonest first

    @property
    def free_slots(self) -> list:
        return [slot for slot in self.slots if slot.state == SlotState.FREE]


class RoomDay(NamedTuple):
    day: date
    placeholder: bool
    rooms: list


def _clock(moment: datetime) -> str:
    return f"{moment.hour % 12 or 12}:{moment:%M %p}"


def booking_when(booking: RoomBooking) -> str:
    """ "Tue Jan 12, 10:00 AM to 10:30 AM" in campus time."""
    start = booking.start_time.astimezone(CAMPUS_TIME_ZONE)
    end = booking.end_time.astimezone(CAMPUS_TIME_ZONE)
    return f"{start:%a %b} {start.day}, {_clock(start)} to {_clock(end)}"


def describe_booking(booking: RoomBooking) -> str:
    """ "Study 4, Atkins, Tue Jan 12, 10:00 AM to 10:30 AM" in campus time, for notifications."""
    return f"{booking.room.name}, {booking.room.building.name}, {booking_when(booking)}"


def _booking_link(booking: RoomBooking) -> str:
    return reverse("building_detail", args=[booking.room.building_id])


def local_today(now: datetime | None = None) -> date:
    return (now or timezone.now()).astimezone(CAMPUS_TIME_ZONE).date()


def bookable_days(now: datetime | None = None) -> list[date]:
    """Today and the days after it that a student may book, in order."""
    today = local_today(now)
    return [today + timedelta(days=offset) for offset in range(ROOM_MAX_ADVANCE_DAYS + 1)]


def _day_snapshot(building: Building, day: date):
    # Noon, not midnight: the day before a daylight-saving change must not land on a missing hour.
    around = datetime.combine(day - timedelta(days=1), time(12), tzinfo=CAMPUS_TIME_ZONE)
    return access_snapshot(around, [building.pk], lookahead_days=2)


def slots_for_day(building: Building, day: date, snapshot=None) -> SlotDay:
    """The 30-minute slots ``building`` offers for the local date ``day``, earliest first.

    A closed day has none. Slots are counted from each opening instant in UTC, in real elapsed
    time (adding to a ZoneInfo datetime would add wall-clock time, which is wrong across a
    daylight-saving change), and a stretch that ends mid-slot offers no partial slot.
    """
    snapshot = snapshot or _day_snapshot(building, day)
    intervals = open_intervals(building, day, snapshot)
    placeholder = intervals is None
    if placeholder:
        intervals = [
            (
                datetime.combine(day, ROOM_PLACEHOLDER_OPEN, tzinfo=CAMPUS_TIME_ZONE),
                datetime.combine(day, ROOM_PLACEHOLDER_CLOSE, tzinfo=CAMPUS_TIME_ZONE),
            )
        ]
    slots = []
    for start, end in intervals:
        cursor, closing = start.astimezone(UTC), end.astimezone(UTC)
        while cursor + SLOT_LENGTH <= closing:
            slots.append(
                Slot(
                    cursor.astimezone(CAMPUS_TIME_ZONE),
                    (cursor + SLOT_LENGTH).astimezone(CAMPUS_TIME_ZONE),
                )
            )
            cursor += SLOT_LENGTH
    return SlotDay(day, slots, placeholder)


def _find_run(building: Building, first_start: datetime, count: int):
    """``(day, run)`` for ``count`` consecutive slots starting at ``first_start``, where ``run`` is
    None when the slot exists but the run does not fit; ``None`` when no day has such a slot.

    The slot belongs to the day it opened on, which for an after-midnight slot is the local date
    before its own.
    """
    local_date = first_start.astimezone(CAMPUS_TIME_ZONE).date()
    for day in (local_date, local_date - timedelta(days=1)):
        slots = slots_for_day(building, day).slots
        for index, slot in enumerate(slots):
            if slot.start.astimezone(UTC) != first_start.astimezone(UTC):
                continue
            run = slots[index : index + count]
            contiguous = len(run) == count and all(
                a.end.astimezone(UTC) == b.start.astimezone(UTC)
                for a, b in zip(run, run[1:], strict=False)
            )
            return day, (run if contiguous else None)
    return None


def _run_slots(user, start: datetime, end: datetime, now: datetime, exclude_pk=None) -> int:
    """How many slots in a row ``user`` would hold if they booked [start, end): the new span plus
    every booking of theirs, in any room, that touches it end to start, and those touching those.
    Two bookings that merely touch are one stretch of sitting, whatever room each is in."""
    mine = [
        (s.astimezone(UTC), e.astimezone(UTC))
        for s, e in RoomBooking.objects.filter(
            user=user, status=RoomBooking.Status.CONFIRMED, end_time__gt=now
        )
        .exclude(pk=exclude_pk)
        .values_list("start_time", "end_time")
    ]
    first, last = start.astimezone(UTC), end.astimezone(UTC)
    grew = True
    while grew:
        grew = False
        for s, e in list(mine):
            if e == first or s == last:
                first, last = min(first, s), max(last, e)
                mine.remove((s, e))
                grew = True
    return round((last - first) / SLOT_LENGTH)


def _hosts_overlapping(user, start: datetime, end: datetime, exclude_pk=None) -> bool:
    """Whether ``user`` already hosts a confirmed booking, in any room, that overlaps [start, end)."""
    return (
        RoomBooking.objects.filter(
            user=user, status=RoomBooking.Status.CONFIRMED, start_time__lt=end, end_time__gt=start
        )
        .exclude(pk=exclude_pk)
        .exists()
    )


def _slot_is_taken(room: StudyRoom, start: datetime, end: datetime, exclude_pk=None) -> bool:
    """Whether a confirmed booking of ``room`` overlaps [start, end). On PostgreSQL the exclusion
    constraint is the real guard and this is a friendlier first answer; SQLite (quick start only)
    has no such constraint, so there this is the only check."""
    return (
        RoomBooking.objects.filter(
            room=room,
            status=RoomBooking.Status.CONFIRMED,
            start_time__lt=end,
            end_time__gt=start,
        )
        .exclude(pk=exclude_pk)
        .exists()
    )


def _validate_slot(room: StudyRoom, first_slot_start: datetime, n_slots, now: datetime):
    """The checks on a wanted booking that need no lock: slot count, room open for booking, not
    started, a real slot, not too far ahead, not past closing, not blocked. Returns the booking's
    (start, end). Shared by booking and moving."""
    if (
        isinstance(n_slots, bool)
        or not isinstance(n_slots, int)
        or not 1 <= n_slots <= ROOM_MAX_SLOTS
    ):
        raise ValidationError(BAD_SLOT_COUNT)
    if not room.is_active:
        raise ValidationError(ROOM_NOT_AVAILABLE)
    if first_slot_start <= now:
        raise ValidationError(SLOT_IN_THE_PAST)
    found = _find_run(room.building, first_slot_start, n_slots)
    if found is None:
        raise ValidationError(NOT_A_SLOT)
    opening_day, run = found
    if opening_day > local_today(now) + timedelta(days=ROOM_MAX_ADVANCE_DAYS):
        raise ValidationError(SLOT_TOO_FAR_AHEAD)
    if run is None:
        raise ValidationError(RUNS_PAST_CLOSING)
    start, end = run[0].start, run[-1].end
    if RoomBlock.objects.filter(room=room, start_time__lt=end, end_time__gt=start).exists():
        raise ValidationError(SLOT_BLOCKED)
    return start, end


def clean_session_title(title: str | None, room: StudyRoom) -> str:
    """The title for a room's session: ``title`` trimmed, or "<room> study session" when blank.
    Raises ``ValidationError`` over ROOM_SESSION_TITLE_MAX characters. Stored as typed: pages,
    emails and the calendar file escape it where they print it."""
    title = (title or "").strip()
    if not title:
        return f"{room.name} study session"[:ROOM_SESSION_TITLE_MAX]
    if len(title) > ROOM_SESSION_TITLE_MAX:
        raise ValidationError(TITLE_TOO_LONG)
    return title


def book_room(
    user,
    room: StudyRoom,
    first_slot_start: datetime,
    n_slots: int,
    *,
    title: str | None = None,
    visibility: str | None = None,
    now: datetime | None = None,
) -> RoomBooking:
    """Book ``n_slots`` consecutive slots of ``room`` starting at ``first_slot_start`` for ``user``.

    A booked slot is a study session: in the same transaction this creates the session (no club,
    held in the room, as big as the room, open unless ``visibility`` says otherwise) with the
    booker as its host and first registrant. ``title`` defaults to "<room> study session".

    Raises ``ValidationError`` with a message for the student when the booking breaks a rule:
    a suspended account, a slot count outside 1..ROOM_MAX_SLOTS, an inactive room, a start that
    is not a slot the building offers, a slot already started, one further ahead than
    ROOM_MAX_ADVANCE_DAYS, a blocked range, ROOM_MAX_ACTIVE_BOOKINGS upcoming bookings already,
    or a slot someone else has. The last holds when two requests race: bookings of one room are
    serialised by a row lock, and on PostgreSQL the database refuses an overlap even without it.
    """
    if timezone.is_naive(first_slot_start):
        raise ValueError("book_room needs a timezone-aware start time.")
    now = now or timezone.now()
    if active_ban(user) is not None:
        raise ValidationError(SUSPENDED_CANNOT_BOOK)
    title = clean_session_title(title, room)
    start, end = _validate_slot(room, first_slot_start, n_slots, now)

    try:
        with transaction.atomic():
            # Lock the room first: two inserts racing on the exclusion constraint can make Postgres
            # report a deadlock instead of a clean conflict. The constraint stays as the backstop.
            StudyRoom.objects.select_for_update().get(pk=room.pk)
            # Then the student, so two requests of theirs cannot both pass the limit. Always in
            # this order (room, then student) so two bookings cannot wait on each other.
            get_user_model().objects.select_for_update().get(pk=user.pk)
            active = RoomBooking.objects.filter(
                user=user, status=RoomBooking.Status.CONFIRMED, end_time__gt=now
            ).count()
            if active >= ROOM_MAX_ACTIVE_BOOKINGS:
                raise ValidationError(TOO_MANY_BOOKINGS)
            if _slot_is_taken(room, start, end):
                raise ValidationError(SLOT_TAKEN)
            if _hosts_overlapping(user, start, end):
                raise ValidationError(ALREADY_HOSTING_THEN)
            if _run_slots(user, start, end, now) > ROOM_MAX_SLOTS:
                raise ValidationError(TOO_LONG_A_RUN)
            session = Event.objects.create(
                club=None,
                created_by=user,
                title=title,
                event_type=Event.EventType.STUDY_GROUP,
                building=room.building,
                location_detail=room_location(room),
                start_time=start,
                end_time=end,
                capacity=room.capacity,
                waitlist_cap=0,
                visibility=visibility or Event.Visibility.OPEN,
            )
            EventRegistration.objects.create(
                user=user, event=session, status=EventRegistration.Status.REGISTERED
            )
            booking = RoomBooking.objects.create(
                room=room,
                user=user,
                event=session,
                start_time=start,
                end_time=end,
                is_demo=room.is_demo,
            )
            notify(
                user=user,
                type="room_booked",
                message=f"Room booked: {describe_booking(booking)}.",
                link_url=_booking_link(booking),
            )
            return booking
    except IntegrityError as error:
        if OVERLAP_CONSTRAINT not in str(error):
            raise
        raise ValidationError(SLOT_TAKEN) from error


def cancel_booking(booking: RoomBooking, actor, reason: str = "", *, now=None) -> RoomBooking:
    """Cancel ``booking``; its slot is free as soon as this returns.

    The owner may cancel their own booking. Staff may cancel anyone's, and must give a reason.
    """
    now = now or timezone.now()
    reason = reason.strip()
    by_owner = actor.pk == booking.user_id
    if not by_owner and not getattr(actor, "is_staff", False):
        raise ValidationError(CANNOT_CANCEL_BOOKING)
    if not by_owner and not reason:
        raise ValidationError(STAFF_CANCEL_NEEDS_REASON)
    with transaction.atomic():
        StudyRoom.objects.select_for_update().get(pk=booking.room_id)  # room first, then the rest
        booking = RoomBooking.objects.select_for_update().select_related("room").get(pk=booking.pk)
        if booking.status != RoomBooking.Status.CONFIRMED:
            raise ValidationError(BOOKING_NOT_CONFIRMED)
        if booking.end_time <= now:
            raise ValidationError(BOOKING_ALREADY_ENDED)
        booking.status = RoomBooking.Status.CANCELLED
        booking.cancel_reason = "" if by_owner else reason
        booking.save(update_fields=["status", "cancel_reason"])
        # The session was held in this room, so it goes with the booking: cancelled for its
        # registrants the same way a host's own cancel does it.
        session = booking.event
        if session is not None and session.status == Event.Status.ACTIVE:
            why = " because its study room booking was cancelled"
            events.cancel_event_as_system(session, why + (f": {reason}" if not by_owner else ""))
        if not by_owner:
            notify(
                user=booking.user,
                type="room_cancelled",
                message=f"Staff cancelled your room booking, {describe_booking(booking)}. "
                f"Reason: {reason}",
                link_url=_booking_link(booking),
            )
        return booking


def _next_host(event: Event, leaving):
    """The earliest-registered member of ``event`` other than ``leaving`` who can take over: still
    registered (so not removed, not waitlisted), an active account, and not suspended. None when
    nobody qualifies. Limits on bookings do not apply to a member who inherits a session."""
    members = (
        EventRegistration.objects.filter(event=event, status=EventRegistration.Status.REGISTERED)
        .exclude(user=leaving)
        .select_related("user")
        .order_by("created_at", "id")
    )
    for registration in members:
        if registration.user.is_active and active_ban(registration.user) is None:
            return registration.user
    return None


def host_leaves(booking: RoomBooking, host) -> object | None:
    """The host of a room's session leaves (Leave, a suspension, or deleting the account).

    The earliest-registered eligible member becomes host: the session's host AND the booking's
    owner change, they are told, and the slot stays taken. If nobody is left the booking and the
    session are cancelled and the slot is free at once. Returns the new host, or None.

    Under the room lock, so a join arriving at the same moment either lands before this looks for
    a successor (and can be chosen) or after the session is cancelled (and is refused): the session
    is never left with a booking and nobody in it. Unsuspending a former host does not give the
    session back. A friends-only session keeps everyone already in it; only new joins are checked
    against the new host's friends.
    """
    with transaction.atomic():
        StudyRoom.objects.select_for_update().get(pk=booking.room_id)
        booking = RoomBooking.objects.select_for_update().get(pk=booking.pk)
        if booking.status != RoomBooking.Status.CONFIRMED or booking.event_id is None:
            return None
        event = Event.objects.select_for_update().get(pk=booking.event_id)
        if event.status != Event.Status.ACTIVE or booking.user_id != host.pk:
            return None
        EventRegistration.objects.filter(
            user=host,
            event=event,
            status__in=(EventRegistration.Status.REGISTERED, EventRegistration.Status.WAITLISTED),
        ).update(status=EventRegistration.Status.CANCELLED, waitlist_position=None)
        activity.record(event, host, activity.Kind.LEFT)
        successor = _next_host(event, host)
        if successor is None:
            booking.status = RoomBooking.Status.CANCELLED
            booking.save(update_fields=["status"])
            event.status = Event.Status.CANCELLED
            event.save(update_fields=["status"])
            return None
        event.created_by = successor
        event.save(update_fields=["created_by"])
        booking.user = successor
        booking.save(update_fields=["user"])
        notify(
            user=successor,
            type="room_host",
            message=f"You are now the host of {event.title}.",
            link_url=reverse("event_detail", args=[event.pk]),
        )
        events.promote_waitlist_after_leave(event)
        return successor


def release_hosted_rooms(user, *, now: datetime | None = None) -> int:
    """Treat ``user`` as leaving every upcoming room session they host: used when they are
    suspended or their account is deleted. Returns how many sessions they hosted."""
    now = now or timezone.now()
    hosted = list(
        RoomBooking.objects.filter(
            user=user, status=RoomBooking.Status.CONFIRMED, end_time__gt=now, event__isnull=False
        ).select_related("event")
    )
    for booking in hosted:
        host_leaves(booking, user)
    return len(hosted)


def move_booking(
    user, booking: RoomBooking, room: StudyRoom, first_slot_start: datetime, *, now=None
) -> RoomBooking:
    """Move ``user``'s booking to the same number of slots starting at ``first_slot_start`` in
    ``room`` (the same room or another). All or nothing: if the new slot is gone or breaks a rule
    the old booking is untouched and the message says so.

    The session moves with it (its time, place and size), the people in it are told, and the
    reminders start over for the new time: the session's through ``Event.save`` noticing a new
    start, the booking's by clearing ``reminder_sent_at``. Both rooms are locked, lowest id first,
    so two moves in opposite directions cannot wait on each other.
    """
    now = now or timezone.now()
    if timezone.is_naive(first_slot_start):
        raise ValueError("move_booking needs a timezone-aware start time.")
    slots = round((booking.end_time - booking.start_time) / SLOT_LENGTH)
    start, end = _validate_slot(room, first_slot_start, slots, now)
    try:
        with transaction.atomic():
            list(
                StudyRoom.objects.select_for_update()
                .filter(pk__in={booking.room_id, room.pk})
                .order_by("pk")
            )
            booking = (
                RoomBooking.objects.select_for_update()
                .select_related("room__building")
                .get(pk=booking.pk)
            )
            if booking.user_id != user.pk:
                raise ValidationError(CANNOT_MOVE_BOOKING)
            if booking.status != RoomBooking.Status.CONFIRMED or booking.end_time <= now:
                raise ValidationError(BOOKING_NOT_ACTIVE)
            if (booking.room_id, booking.start_time) == (room.pk, start):
                raise ValidationError(MOVE_SAME_PLACE)
            if (
                _slot_is_taken(room, start, end, booking.pk)
                or _hosts_overlapping(user, start, end, booking.pk)
                or _run_slots(user, start, end, now, booking.pk) > ROOM_MAX_SLOTS
            ):
                raise ValidationError(MOVE_SLOT_TAKEN)
            event = None
            if booking.event_id is not None:
                event = Event.objects.select_for_update().get(pk=booking.event_id)
            if event is not None and event.status == Event.Status.ACTIVE:
                joined = EventRegistration.objects.filter(
                    event=event, status=EventRegistration.Status.REGISTERED
                ).count()
                if joined > room.capacity:
                    raise ValidationError(MOVE_ROOM_TOO_SMALL)
                before = event_emails.snapshot(event)
                event.start_time, event.end_time = start, end
                event.building = room.building
                event.location_detail = room_location(room)
                event.capacity = room.capacity
                event.save()  # a new start time also resets everyone's "starts soon" reminders
                event_emails.notify_event_changed(event, before)
            booking.room, booking.start_time, booking.end_time = room, start, end
            booking.reminder_sent_at = None
            booking.is_demo = room.is_demo
            booking.save()
            if event is not None and event.status == Event.Status.ACTIVE:
                where = f"{room_location(room)}, {room.building.name}"
                for member in EventRegistration.objects.filter(
                    event=event,
                    status__in=(
                        EventRegistration.Status.REGISTERED,
                        EventRegistration.Status.WAITLISTED,
                    ),
                ).exclude(user=user):
                    notify(
                        user=member.user,
                        type="room_moved",
                        message=f"{event.title} moved to {where}, {booking_when(booking)}.",
                        link_url=reverse("event_detail", args=[event.pk]),
                    )
            return booking
    except IntegrityError as error:
        if OVERLAP_CONSTRAINT not in str(error):
            raise
        raise ValidationError(MOVE_SLOT_TAKEN) from error


def apply_block(block: RoomBlock, actor, *, now: datetime | None = None) -> int:
    """Cancel every upcoming confirmed booking of ``block``'s room that overlaps the blocked range,
    with the block's reason: each host is told, and each session is cancelled for the people in it
    with the same reason. Returns how many bookings were cancelled. Called when staff save a block
    in the admin; a booking made later cannot overlap the block (``_validate_slot``)."""
    now = now or timezone.now()
    overlapping = list(
        RoomBooking.objects.filter(
            room=block.room,
            status=RoomBooking.Status.CONFIRMED,
            start_time__lt=block.end_time,
            end_time__gt=max(block.start_time, now),
        )
    )
    cancelled = 0
    for booking in overlapping:
        try:
            cancel_booking(booking, actor, f"Room unavailable: {block.reason}", now=now)
        except ValidationError:
            continue  # cancelled or ended since the list was read: nothing left to do for it
        cancelled += 1
    return cancelled


def reassign_host(booking: RoomBooking, new_host, actor) -> RoomBooking:
    """Staff hand a room session to ``new_host`` (any active, unsuspended student): the session's
    host and the booking's owner both change, the new host is registered (taking a seat) and both
    hosts are told. Under the room lock like every other change."""
    if not getattr(actor, "is_staff", False):
        raise ValidationError(CANNOT_CANCEL_BOOKING)
    with transaction.atomic():
        StudyRoom.objects.select_for_update().get(pk=booking.room_id)
        booking = RoomBooking.objects.select_for_update().get(pk=booking.pk)
        if (
            booking.status != RoomBooking.Status.CONFIRMED
            or booking.event_id is None
            or booking.end_time <= timezone.now()
        ):
            raise ValidationError(BOOKING_NOT_ACTIVE)
        if not new_host.is_active or active_ban(new_host) is not None:
            raise ValidationError(
                "That student cannot host: their account is suspended or inactive."
            )
        if booking.user_id == new_host.pk:
            return booking
        event = Event.objects.select_for_update().get(pk=booking.event_id)
        registration = EventRegistration.objects.filter(user=new_host, event=event).first()
        if registration is None or registration.status != EventRegistration.Status.REGISTERED:
            taken = EventRegistration.objects.filter(
                event=event, status=EventRegistration.Status.REGISTERED
            ).count()
            if event.capacity is not None and taken >= event.capacity:
                raise ValidationError("The session is full, so there is no seat for a new host.")
            if registration is None:
                EventRegistration.objects.create(
                    user=new_host, event=event, status=EventRegistration.Status.REGISTERED
                )
            else:
                registration.status = EventRegistration.Status.REGISTERED
                registration.waitlist_position = None
                registration.save()
        former = booking.user
        event.created_by = new_host
        event.save(update_fields=["created_by"])
        booking.user = new_host
        booking.save(update_fields=["user"])
        link = reverse("event_detail", args=[event.pk])
        notify(
            user=new_host,
            type="room_host",
            message=f"You are now the host of {event.title}.",
            link_url=link,
        )
        notify(
            user=former,
            type="room_host",
            message=f"Staff made someone else the host of {event.title}.",
            link_url=link,
        )
        return booking


def release_bookings_of(event: Event) -> int:
    """For staff cancelling a session in the admin: free the slot of any confirmed booking that
    holds ``event``. Returns how many were freed."""
    return RoomBooking.objects.filter(event=event, status=RoomBooking.Status.CONFIRMED).update(
        status=RoomBooking.Status.CANCELLED
    )


PLACEHOLDER_ROOM_COUNT = 6


def add_placeholder_rooms(
    building: Building, count: int = PLACEHOLDER_ROOM_COUNT
) -> tuple[int, int]:
    """Give ``building`` ``count`` labelled demo rooms ("Placeholder Room 1"...), for a deployment
    with no shell to run the seed. Returns ``(created, already_there)``. Rooms are matched by
    name, so a second run adds nothing and never overwrites a staff edit."""
    created = 0
    for number in range(1, count + 1):
        _, was_created = StudyRoom.objects.get_or_create(
            building=building,
            name=f"Placeholder Room {number}",
            defaults={
                "floor": "1",
                "capacity": 4,
                "amenities": "Placeholder, not a real room",
                "is_demo": True,
            },
        )
        created += was_created
    return created, count - created


def is_room_session(event: Event) -> bool:
    """Whether ``event`` is held in a booked room (its booking is confirmed)."""
    return RoomBooking.objects.filter(event=event, status=RoomBooking.Status.CONFIRMED).exists()


def room_location(room: StudyRoom) -> str:
    """ "Study 4, floor 2": what a session held in ``room`` shows as its place."""
    return f"{room.name}, floor {room.floor}" if room.floor else room.name


def attach_session(user, booking: RoomBooking, event: Event, *, now: datetime | None = None):
    """Hold the study session ``event`` in the room ``booking`` reserved: the session's place
    becomes the room's building, name and floor.

    Only the booking's owner may, and only for a study session they host (a club event cannot be
    moved into a student's room). A booking carries at most one active session, and a session sits
    in at most one booking. The session has to fit inside the booked time.
    """
    now = now or timezone.now()
    if user.pk != booking.user_id:
        raise ValidationError(NOT_YOUR_BOOKING)
    if event.club_id is not None or event.created_by_id != user.pk:
        raise ValidationError(NOT_YOUR_SESSION)
    with transaction.atomic():
        booking = RoomBooking.objects.select_for_update().select_related("room").get(pk=booking.pk)
        event = Event.objects.select_for_update().get(pk=event.pk)
        if booking.status != RoomBooking.Status.CONFIRMED or booking.end_time <= now:
            raise ValidationError(BOOKING_NOT_ACTIVE)
        if event.status != Event.Status.ACTIVE:
            raise ValidationError(SESSION_NOT_ACTIVE)
        if booking.event_id is not None and booking.event.status == Event.Status.ACTIVE:
            raise ValidationError(BOOKING_HAS_SESSION)
        if (
            RoomBooking.objects.filter(event=event, status=RoomBooking.Status.CONFIRMED)
            .exclude(pk=booking.pk)
            .exists()
        ):
            raise ValidationError(SESSION_HAS_ROOM)
        if event.start_time < booking.start_time or event.end_time > booking.end_time:
            raise ValidationError(SESSION_OUTSIDE_BOOKING)
        event.building = booking.room.building
        event.location_detail = room_location(booking.room)
        event.save(update_fields=["building", "location_detail"])
        booking.event = event
        booking.save(update_fields=["event"])
        return booking


def _may_see_session(event: Event, viewer_id, viewer_status, friend_ids) -> bool:
    """The rule for who sees a room session's title and head count: only a signed-in student, and
    for a friends-only session only its host, someone already in it, or a friend of its host."""
    if viewer_id is None or event.status != Event.Status.ACTIVE:
        return False
    if event.visibility == Event.Visibility.OPEN:
        return True
    return (
        event.created_by_id == viewer_id
        or viewer_status
        in (
            EventRegistration.Status.REGISTERED,
            EventRegistration.Status.WAITLISTED,
            EventRegistration.Status.INVITED,
        )
        or event.created_by_id in friend_ids
    )


def open_rooms(building: Building, day: date, *, user=None, now: datetime | None = None) -> RoomDay:
    """Every active room in ``building`` with the state of each of ``day``'s slots: free, taken,
    blocked, already past, the viewer's own, or one they joined. A taken slot also carries its
    session (title, "n of capacity", whether the viewer can join) when the viewer may see it. A
    constant number of queries however many rooms and sessions there are.

    ``day`` is a local date. Rooms are listed even on a closed day, with no slots.
    """
    now = now or timezone.now()
    slot_day = slots_for_day(building, day)
    rooms = list(StudyRoom.objects.filter(building=building, is_active=True))
    if not slot_day.slots or not rooms:
        return RoomDay(day, slot_day.placeholder, [RoomAvailability(r, []) for r in rooms])

    window_start, window_end = slot_day.slots[0].start, slot_day.slots[-1].end
    bookings: dict[int, list] = {}
    for booking in RoomBooking.objects.filter(
        room__in=rooms,
        status=RoomBooking.Status.CONFIRMED,
        start_time__lt=window_end,
        end_time__gt=window_start,
    ).select_related("event"):
        bookings.setdefault(booking.room_id, []).append(booking)
    blocks: dict[int, list] = {}
    for block in RoomBlock.objects.filter(
        room__in=rooms, start_time__lt=window_end, end_time__gt=window_start
    ).only("room_id", "start_time", "end_time"):
        blocks.setdefault(block.room_id, []).append(block)

    user_id = user.pk if getattr(user, "is_authenticated", False) else None
    event_ids = [b.event_id for group in bookings.values() for b in group if b.event_id]
    registered_count: dict[int, int] = {}
    viewer_status: dict[int, str] = {}
    friend_ids: set = set()
    if event_ids:
        for event_id, member_id, status in EventRegistration.objects.filter(
            event_id__in=event_ids
        ).values_list("event_id", "user_id", "status"):
            if status == EventRegistration.Status.REGISTERED:
                registered_count[event_id] = registered_count.get(event_id, 0) + 1
            if member_id == user_id:
                viewer_status[event_id] = status
        if user_id is not None:
            friend_ids = set(friend_ids_of(user))

    def session_info(booking):
        event = booking.event
        if event is None:
            return None
        status = viewer_status.get(event.pk)
        if not _may_see_session(event, user_id, status, friend_ids):
            return None
        count = registered_count.get(event.pk, 0)
        in_it = status in (EventRegistration.Status.REGISTERED, EventRegistration.Status.WAITLISTED)
        full = event.capacity is not None and count >= event.capacity
        hosting = event.created_by_id == user_id
        return SessionInfo(
            event_id=event.pk,
            booking_id=booking.pk,
            title=event.title,
            start=booking.start_time,
            end=booking.end_time,
            registered=count,
            capacity=event.capacity,
            hosting=hosting,
            joined=in_it and not hosting,
            joinable=(
                not in_it
                and not hosting
                and not full
                and status != EventRegistration.Status.REMOVED_BY_OFFICER
                and booking.end_time > now
            ),
            full=full and not in_it,
        )

    result = []
    for room in rooms:
        statuses, seen = [], {}
        for slot in slot_day.slots:
            taken_by = next(
                (
                    b
                    for b in bookings.get(room.pk, [])
                    if b.start_time < slot.end and b.end_time > slot.start
                ),
                None,
            )
            info = None
            if taken_by is not None:
                info = seen[taken_by.pk] if taken_by.pk in seen else session_info(taken_by)
                seen[taken_by.pk] = info
                if taken_by.user_id == user_id:
                    state = SlotState.MINE
                elif info is not None and info.joined:
                    state = SlotState.JOINED
                else:
                    state = SlotState.TAKEN
            elif any(
                b.start_time < slot.end and b.end_time > slot.start for b in blocks.get(room.pk, [])
            ):
                state = SlotState.BLOCKED
            elif slot.start <= now:
                state = SlotState.PAST
            else:
                state = SlotState.FREE
            mine_id = taken_by.pk if state == SlotState.MINE else None
            statuses.append(SlotStatus(slot.start, slot.end, state, info, mine_id))
        sessions = tuple(sorted((i for i in seen.values() if i is not None), key=lambda i: i.start))
        result.append(RoomAvailability(room, statuses, sessions))
    return RoomDay(day, slot_day.placeholder, result)


def session_for_slot(room: StudyRoom, first_start: datetime, n_slots: int, user) -> Event | None:
    """The open-to-this-viewer session already held in ``room`` over the slots the viewer tried to
    book, for the "Join that session instead" link; None when there is none or they may not see it.
    """
    end = first_start + n_slots * SLOT_LENGTH
    booking = (
        RoomBooking.objects.filter(
            room=room,
            status=RoomBooking.Status.CONFIRMED,
            start_time__lt=end,
            end_time__gt=first_start,
            event__isnull=False,
        )
        .select_related("event")
        .first()
    )
    if booking is None:
        return None
    status = (
        EventRegistration.objects.filter(event=booking.event, user=user)
        .values_list("status", flat=True)
        .first()
    )
    friends = set(friend_ids_of(user))
    if not _may_see_session(booking.event, user.pk, status, friends):
        return None
    if status in (
        EventRegistration.Status.REGISTERED,
        EventRegistration.Status.WAITLISTED,
        EventRegistration.Status.REMOVED_BY_OFFICER,
    ):
        return None
    return booking.event


class MyRoom(NamedTuple):
    """One line of "My study rooms": a booking the student hosts, or a room session they joined."""

    booking: RoomBooking
    event: Event | None
    hosting: bool
    others: int  # people in the session besides the student, for "Leave" on a hosted one


def my_study_rooms(user, *, now: datetime | None = None) -> list:
    """The student's upcoming room sessions, soonest first: bookings they host (with or without a
    session) and sessions in a booked room that they have joined. A fixed number of queries."""
    now = now or timezone.now()
    hosted = list(upcoming_bookings(user, now=now))
    joined = list(
        RoomBooking.objects.filter(
            status=RoomBooking.Status.CONFIRMED,
            end_time__gt=now,
            event__registrations__user=user,
            event__registrations__status__in=(
                EventRegistration.Status.REGISTERED,
                EventRegistration.Status.WAITLISTED,
            ),
        )
        .exclude(user=user)
        .select_related("room", "room__building", "event")
        .distinct()
    )
    event_ids = [b.event_id for b in hosted + joined if b.event_id]
    counts: dict[int, int] = {}
    if event_ids:
        for event_id, member_id in EventRegistration.objects.filter(
            event_id__in=event_ids, status=EventRegistration.Status.REGISTERED
        ).values_list("event_id", "user_id"):
            if member_id != user.pk:
                counts[event_id] = counts.get(event_id, 0) + 1
    rows = [MyRoom(b, b.event, True, counts.get(b.event_id, 0)) for b in hosted]
    rows += [MyRoom(b, b.event, False, counts.get(b.event_id, 0)) for b in joined]
    return sorted(rows, key=lambda row: row.booking.start_time)


def upcoming_bookings(user, *, now: datetime | None = None):
    """``user``'s confirmed bookings that have not ended, soonest first."""
    return (
        RoomBooking.objects.filter(
            user=user, status=RoomBooking.Status.CONFIRMED, end_time__gt=now or timezone.now()
        )
        .select_related("room", "room__building", "event")
        .order_by("start_time")
    )


def send_room_reminders(*, now: datetime | None = None) -> int:
    """Remind each student whose confirmed booking starts within ROOM_REMINDER_LEAD_MINUTES, once.
    Returns how many reminders were sent.

    Only a booking with no session: a booking that holds a study session is reminded by the
    session's own reminder (``events.send_session_reminders``, to everyone in it), so the host does
    not get two. That makes this job matter only for a booking made before bookings had sessions.

    The booking is marked before its reminder goes out, with an update that only succeeds for a
    booking not yet marked, so a repeat or overlapping run never sends the same one twice.
    """
    now = now or timezone.now()
    due = RoomBooking.objects.filter(
        status=RoomBooking.Status.CONFIRMED,
        event__isnull=True,
        reminder_sent_at__isnull=True,
        start_time__gt=now,
        start_time__lte=now + timedelta(minutes=ROOM_REMINDER_LEAD_MINUTES),
    ).select_related("room", "room__building")
    sent = 0
    for booking in due:
        marked = RoomBooking.objects.filter(pk=booking.pk, reminder_sent_at__isnull=True).update(
            reminder_sent_at=now
        )
        if not marked:
            continue
        notify(
            user=booking.user,
            type="room_reminder",
            message=f"Your room booking starts soon: {describe_booking(booking)}.",
            link_url=_booking_link(booking),
        )
        sent += 1
    return sent

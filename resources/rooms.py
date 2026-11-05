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

from resources import events
from resources.access import CAMPUS_TIME_ZONE, access_snapshot, open_intervals
from resources.bans import active_ban
from resources.models import Building, Event, RoomBlock, RoomBooking, StudyRoom
from resources.notifications import notify
from resources.room_rules import (
    ROOM_MAX_ACTIVE_BOOKINGS,
    ROOM_MAX_ADVANCE_DAYS,
    ROOM_MAX_SLOTS,
    ROOM_PLACEHOLDER_CLOSE,
    ROOM_PLACEHOLDER_OPEN,
    ROOM_REMINDER_LEAD_MINUTES,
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
    MINE = "mine"


class SlotStatus(NamedTuple):
    start: datetime
    end: datetime
    state: str


class RoomAvailability(NamedTuple):
    room: StudyRoom
    slots: list

    @property
    def free_slots(self) -> list:
        return [slot for slot in self.slots if slot.state == SlotState.FREE]


class RoomDay(NamedTuple):
    day: date
    placeholder: bool
    rooms: list


def _clock(moment: datetime) -> str:
    return f"{moment.hour % 12 or 12}:{moment:%M %p}"


def describe_booking(booking: RoomBooking) -> str:
    """ "Study 4, Atkins, Tue Jan 12, 10:00 AM to 10:30 AM" in campus time, for notifications."""
    start = booking.start_time.astimezone(CAMPUS_TIME_ZONE)
    end = booking.end_time.astimezone(CAMPUS_TIME_ZONE)
    return (
        f"{booking.room.name}, {booking.room.building.name}, "
        f"{start:%a %b} {start.day}, {_clock(start)} to {_clock(end)}"
    )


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


def _slot_is_taken(room: StudyRoom, start: datetime, end: datetime) -> bool:
    """Whether a confirmed booking of ``room`` overlaps [start, end). On PostgreSQL the exclusion
    constraint is the real guard and this is a friendlier first answer; SQLite (quick start only)
    has no such constraint, so there this is the only check."""
    return RoomBooking.objects.filter(
        room=room,
        status=RoomBooking.Status.CONFIRMED,
        start_time__lt=end,
        end_time__gt=start,
    ).exists()


def book_room(
    user, room: StudyRoom, first_slot_start: datetime, n_slots: int, *, now: datetime | None = None
) -> RoomBooking:
    """Book ``n_slots`` consecutive slots of ``room`` starting at ``first_slot_start`` for ``user``.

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
            booking = RoomBooking.objects.create(
                room=room, user=user, start_time=start, end_time=end, is_demo=room.is_demo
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
            events.cancel_event_as_system(session, " because its study room booking was cancelled")
        if not by_owner:
            notify(
                user=booking.user,
                type="room_cancelled",
                message=f"Staff cancelled your room booking, {describe_booking(booking)}. "
                f"Reason: {reason}",
                link_url=_booking_link(booking),
            )
        return booking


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


def open_rooms(building: Building, day: date, *, user=None, now: datetime | None = None) -> RoomDay:
    """Every active room in ``building`` with the state of each of ``day``'s slots: free, taken,
    blocked, already past, or (for ``user``) their own booking. A constant number of queries
    however many rooms there are.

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
    ).only("room_id", "user_id", "start_time", "end_time"):
        bookings.setdefault(booking.room_id, []).append(booking)
    blocks: dict[int, list] = {}
    for block in RoomBlock.objects.filter(
        room__in=rooms, start_time__lt=window_end, end_time__gt=window_start
    ).only("room_id", "start_time", "end_time"):
        blocks.setdefault(block.room_id, []).append(block)

    user_id = user.pk if getattr(user, "is_authenticated", False) else None
    result = []
    for room in rooms:
        statuses = []
        for slot in slot_day.slots:
            taken_by = next(
                (
                    b
                    for b in bookings.get(room.pk, [])
                    if b.start_time < slot.end and b.end_time > slot.start
                ),
                None,
            )
            if taken_by is not None:
                state = SlotState.MINE if taken_by.user_id == user_id else SlotState.TAKEN
            elif any(
                b.start_time < slot.end and b.end_time > slot.start for b in blocks.get(room.pk, [])
            ):
                state = SlotState.BLOCKED
            elif slot.start <= now:
                state = SlotState.PAST
            else:
                state = SlotState.FREE
            statuses.append(SlotStatus(slot.start, slot.end, state))
        result.append(RoomAvailability(room, statuses))
    return RoomDay(day, slot_day.placeholder, result)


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

    The booking is marked before its reminder goes out, with an update that only succeeds for a
    booking not yet marked, so a repeat or overlapping run never sends the same one twice.
    """
    now = now or timezone.now()
    due = RoomBooking.objects.filter(
        status=RoomBooking.Status.CONFIRMED,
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

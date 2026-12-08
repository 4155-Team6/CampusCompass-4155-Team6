"""Keep the Study groups page populated with demo study sessions (``seed_study_demo``).

Every session made here has ``Event.is_demo`` set and a description saying it is not real. Only
those rows are ever changed or deleted.

In-person and hybrid sessions are booked into the seeded demo study rooms through
``rooms.book_room``, so the room-overlap constraint and the booking limits apply to them; one
booking is at most an hour. Real (non-demo) rooms are never booked. Online sessions have no room and
last 60 to 120 minutes, as do in-person ones on a database with no demo rooms.
"""

import random
from datetime import datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from resources import rooms
from resources.access import CAMPUS_TIME_ZONE
from resources.demo_accounts import DEMO_ATTENDEE_PREFIX, DEMO_HOST_PREFIX, is_demo_account
from resources.events import register_for_event
from resources.models import Building, Event, EventRegistration, RoomBooking, StudyRoom
from resources.room_rules import ROOM_MAX_ACTIVE_BOOKINGS, ROOM_MAX_SLOTS

HOST_COUNT = 6
# Enough to fill the largest session and put people on its waitlist.
ATTENDEE_COUNT = 10
MIN_SEATS, MAX_SEATS = 3, 8
WAITLIST_CAP = 3
FULL_SESSIONS = 2
DAYS_AHEAD = 7  # today and the six days after it
PER_NEAR_DAY = 2  # today and the next two days get this many first, so "today" is never bare
FIRST_START, LAST_START = time(9, 0), time(21, 0)
DURATIONS = (60, 90, 120)
ATTEMPTS = 6  # the first try and five retries with another slot

DEMO_NOTE = "Demo data: this is a sample study session, not a real meeting."
ONLINE_LINK = "https://example.com/campus-compass-demo-session"
COURSES = (
    ("ITSC 1212", "Java lab practice"),
    ("ITSC 2214", "Data structures review"),
    ("ITSC 3155", "Software engineering project time"),
    ("MATH 1241", "Calculus problem set"),
    ("MATH 2164", "Matrices and linear algebra"),
    ("STAT 2122", "Statistics homework help"),
    ("PHYS 2101", "Physics exam prep"),
    ("CHEM 1251", "General chemistry review"),
    ("ENGL 1101", "Essay peer review"),
    ("ECON 2101", "Microeconomics study group"),
)
MODES = (Event.MeetingMode.IN_PERSON, Event.MeetingMode.ONLINE, Event.MeetingMode.HYBRID)

# Refusals from book_room that a different slot can get around. Anything else is a real problem.
RETRY_WITH_ANOTHER_SLOT = frozenset(
    {rooms.SLOT_TAKEN, rooms.SLOT_BLOCKED, rooms.ALREADY_HOSTING_THEN, rooms.TOO_LONG_A_RUN}
)


class DemoAccountConflict(Exception):
    """A demo username belongs to an account that is not a demo account."""


def _demo_users(prefix, count, first_name):
    users = []
    for number in range(1, count + 1):
        user, created = get_user_model().objects.get_or_create(
            username=f"{prefix}{number}",
            defaults={"first_name": first_name, "last_name": str(number), "password": "!"},
        )
        # "!" is Django's unusable-password marker, so the account never has a usable one.
        if not created and not is_demo_account(user):
            raise DemoAccountConflict(
                f"The account {user.username} has an email or a password, so it is not a demo "
                "account and will not be used. Rename or remove it, then run this again."
            )
        users.append(user)
    return users


def _upcoming(now):
    return Event.objects.filter(
        is_demo=True, club__isnull=True, status=Event.Status.ACTIVE, start_time__gt=now
    )


def cleanup(*, now, days) -> int:
    """Delete the demo sessions that ended more than ``days`` days ago, with the room bookings the
    demo hosts made for them. Returns how many sessions were deleted."""
    with transaction.atomic():
        old = Event.objects.filter(is_demo=True, end_time__lt=now - timedelta(days=days))
        count = old.count()
        RoomBooking.objects.filter(
            event__in=old, user__username__startswith=DEMO_HOST_PREFIX
        ).delete()
        old.delete()
    return count


def _day_order(now, today):
    """The day offsets to try for the next new session, best first."""
    counts = dict.fromkeys(range(DAYS_AHEAD), 0)
    for start in _upcoming(now).values_list("start_time", flat=True):
        offset = (start.astimezone(CAMPUS_TIME_ZONE).date() - today).days
        if offset in counts:
            counts[offset] += 1
    near = [day for day in range(3) if counts[day] < PER_NEAR_DAY]
    later = sorted((day for day in counts if day not in near), key=lambda d: (d == 0, counts[d], d))
    return near + later


def _starts_ok(start, now) -> bool:
    local = start.astimezone(CAMPUS_TIME_ZONE)
    return start > now and local.minute in (0, 30) and FIRST_START <= local.time() <= LAST_START


def _room_slots(day, demo_rooms, now):
    """Every ``(room, start)`` where an hour could be booked in a demo room on ``day``."""
    found = []
    slots_by_building = {}
    for room in demo_rooms:
        if room.building_id not in slots_by_building:
            slots_by_building[room.building_id] = rooms.slots_for_day(room.building, day).slots
        slots = slots_by_building[room.building_id]
        for first, last in zip(slots, slots[ROOM_MAX_SLOTS - 1 :], strict=False):
            span = last.end - first.start
            if span == ROOM_MAX_SLOTS * rooms.SLOT_LENGTH and _starts_ok(first.start, now):
                found.append((room, first.start))
    return found


def _open_times(day, now):
    """Every :00 and :30 start a session without a room may have on ``day``."""
    start = datetime.combine(day, FIRST_START, tzinfo=CAMPUS_TIME_ZONE)
    last = datetime.combine(day, LAST_START, tzinfo=CAMPUS_TIME_ZONE)
    while start <= last:
        if _starts_ok(start, now):
            yield start
        start += timedelta(minutes=30)


def _free_hosts(hosts, start, end, *, now, needs_room):
    """The hosts with nothing at that time, least busy first."""
    free = []
    for host in hosts:
        mine = _upcoming(now).filter(created_by=host)
        if Event.objects.filter(
            created_by=host,
            status=Event.Status.ACTIVE,
            start_time__lt=end,
            end_time__gt=start,
        ).exists():
            continue
        if needs_room and (
            RoomBooking.objects.filter(
                user=host, status=RoomBooking.Status.CONFIRMED, end_time__gt=now
            ).count()
            >= ROOM_MAX_ACTIVE_BOOKINGS
        ):
            continue
        free.append((mine.count(), host.pk, host))
    return [host for _count, _pk, host in sorted(free)]


def _try_create(*, day, mode, hosts, demo_rooms, buildings, now, rng):
    """One new session on ``day``, or None when ``ATTEMPTS`` different slots were all refused."""
    needs_room = mode != Event.MeetingMode.ONLINE and bool(demo_rooms)
    if needs_room:
        options = _room_slots(day, demo_rooms, now)
    else:
        options = [(None, start) for start in _open_times(day, now)]
    course, title = rng.choice(COURSES)
    for room, start in rng.sample(options, min(ATTEMPTS, len(options))):
        minutes = ROOM_MAX_SLOTS * rooms.ROOM_SLOT_MINUTES if room else rng.choice(DURATIONS)
        end = start + timedelta(minutes=minutes)
        free = _free_hosts(hosts, start, end, now=now, needs_room=room is not None)
        if not free:
            continue
        details = {
            "description": DEMO_NOTE,
            "course_tag": course,
            "meeting_mode": mode,
            "waitlist_cap": WAITLIST_CAP,
            "external_link": "" if mode == Event.MeetingMode.IN_PERSON else ONLINE_LINK,
            "is_demo": True,
        }
        seats = rng.randint(MIN_SEATS, MAX_SEATS)
        if room is None:
            online = mode == Event.MeetingMode.ONLINE
            return Event.objects.create(
                club=None,
                created_by=free[0],
                title=title,
                event_type=Event.EventType.STUDY_GROUP,
                building=None if online or not buildings else rng.choice(buildings),
                start_time=start,
                end_time=end,
                capacity=seats,
                **details,
            )
        try:
            with transaction.atomic():
                booking = rooms.book_room(
                    free[0], room, start, ROOM_MAX_SLOTS, title=title, now=now
                )
                session = booking.event
                for name, value in details.items():
                    setattr(session, name, value)
                session.capacity = min(seats, room.capacity)
                session.save()
                return session
        except ValidationError as error:
            if not RETRY_WITH_ANOTHER_SLOT.intersection(error.messages):
                raise
            # Expected: someone has that room or hour. The next pass tries another slot.
    return None


def _count(event, status):
    return EventRegistration.objects.filter(event=event, status=status).count()


def _is_full_with_waitlist(event):
    return (
        _count(event, EventRegistration.Status.REGISTERED) >= event.capacity
        and _count(event, EventRegistration.Status.WAITLISTED) > 0
    )


def _fill(event, attendees, *, rng):
    """Seat demo attendees in ``event`` until it is full and has one or two waiting."""
    waiting = rng.randint(1, 2)
    taken = set(EventRegistration.objects.filter(event=event).values_list("user_id", flat=True))
    for attendee in attendees:
        if _count(event, EventRegistration.Status.WAITLISTED) >= waiting:
            return
        if attendee.pk not in taken:
            register_for_event(user=attendee, event=event)


def seed(*, target, cleanup_days, now=None, rng=None):
    """Clean up old demo sessions, top the upcoming ones up to ``target`` and make sure
    ``FULL_SESSIONS`` of them are full with a waitlist.

    Returns ``{"deleted": int, "created": [Event], "skipped": int, "full": [Event]}``, where
    ``full`` holds the sessions filled by this run and ``skipped`` counts sessions for which no
    free slot was found.
    """
    now = now or timezone.now()
    rng = rng or random.Random()
    hosts = _demo_users(DEMO_HOST_PREFIX, HOST_COUNT, "Demo host")
    attendees = _demo_users(DEMO_ATTENDEE_PREFIX, ATTENDEE_COUNT, "Demo student")
    deleted = cleanup(now=now, days=cleanup_days)

    demo_rooms = list(
        StudyRoom.objects.filter(
            is_demo=True, is_active=True, capacity__gte=MIN_SEATS
        ).select_related("building")
    )
    buildings = list(Building.objects.all())
    today = rooms.local_today(now)
    created, skipped = [], 0
    existing = _upcoming(now).count()
    for number in range(existing, target):
        for offset in _day_order(now, today):
            session = _try_create(
                day=today + timedelta(days=offset),
                mode=MODES[number % len(MODES)],
                hosts=hosts,
                demo_rooms=demo_rooms,
                buildings=buildings,
                now=now,
                rng=rng,
            )
            # Today may have no hours left; any other refusal skips this session.
            if session is not None or offset != 0:
                break
        if session is None:
            skipped += 1
        else:
            created.append(session)

    upcoming = list(_upcoming(now).order_by("start_time"))
    full = [event for event in upcoming if _is_full_with_waitlist(event)]
    filled = []
    demo_ids = {user.pk for user in hosts + attendees}
    for event in rng.sample(upcoming, len(upcoming)):
        if len(full) + len(filled) >= FULL_SESSIONS:
            break
        # Never fill up a session a real student has joined.
        others = EventRegistration.objects.filter(event=event).exclude(user_id__in=demo_ids)
        if event not in full and not others.exists():
            _fill(event, attendees, rng=rng)
            filled.append(event)

    return {"deleted": deleted, "created": created, "skipped": skipped, "full": filled}

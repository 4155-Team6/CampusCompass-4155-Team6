"""Demo study rooms and bookings (Phase 16 task 8), loaded by ``seed_demo``.

These are placeholders, not the library's real inventory: Campus Compass does not connect to the
library's reservation system. Every room and booking made here has ``is_demo=True``, and the pages
and admin label it "Demo reservation (not an official booking)".

Safe to run again. Rooms are matched by (building, name) and updated, never duplicated. Bookings
are placed relative to today, so each run moves them forward with the date (the way ``seed_demo``
re-anchors events): a seeded booking is the one at the same room, student and time of day, and a
second run on the same day changes nothing. A booking a student made themselves is never touched,
because it does not match a seed row's room, student and time of day.
"""

from datetime import datetime, time, timedelta

from django.utils import timezone

from resources.access import CAMPUS_TIME_ZONE
from resources.models import Building, Event, EventRegistration, RoomBooking, StudyRoom
from resources.room_rules import ROOM_SLOT_MINUTES
from resources.rooms import room_location

# (building, name, floor, capacity, amenities). "Demo" is in every name so no one mistakes them
# for the library's own rooms.
DEMO_ROOMS = [
    ("Atkins", "Demo Study Room A1", "1", 4, "Whiteboard, screen"),
    ("Atkins", "Demo Study Room A2", "1", 4, "Whiteboard"),
    ("Atkins", "Demo Study Room A3", "2", 6, "Whiteboard, screen, outlets"),
    ("Atkins", "Demo Study Room A4", "2", 6, "Screen, outlets"),
    ("Atkins", "Demo Study Room B1", "3", 8, "Whiteboard, screen, outlets"),
    ("Atkins", "Demo Study Room B2", "3", 8, "Whiteboard, outlets"),
    ("Atkins", "Demo Study Room B3", "3", 4, "Quiet, whiteboard"),
    ("Atkins", "Demo Study Room C1", "4", 10, "Large table, screen, whiteboard"),
    ("Atkins", "Demo Study Room C2", "4", 6, "Quiet, outlets"),
    ("Atkins", "Demo Study Room C3", "4", 2, "Quiet, single desk pair"),
    ("Fretwell", "Demo Group Room 1", "1", 6, "Whiteboard, outlets"),
    ("Fretwell", "Demo Group Room 2", "2", 8, "Screen, whiteboard"),
    ("Popp Martin Student Union", "Demo Meeting Nook 1", "2", 4, "Outlets"),
    ("Popp Martin Student Union", "Demo Meeting Nook 2", "2", 6, "Screen, outlets"),
]

# (room name, days from today, start hour, start minute, slots, student). Spread over the next
# few days and across the day. No two rows of one room overlap, and no two share a time of day.
DEMO_BOOKINGS = [
    ("Demo Study Room A1", 0, 9, 0, 2, 0),
    ("Demo Study Room A1", 0, 14, 0, 1, 1),
    ("Demo Study Room A2", 0, 11, 30, 2, 1),
    ("Demo Study Room A3", 0, 13, 0, 2, 2),
    ("Demo Study Room A3", 1, 10, 0, 2, 0),
    ("Demo Study Room A4", 0, 16, 0, 2, 0),
    ("Demo Study Room B1", 0, 10, 30, 1, 2),
    ("Demo Study Room B1", 0, 15, 30, 2, 1),
    ("Demo Study Room B2", 1, 12, 0, 2, 1),
    ("Demo Study Room B3", 0, 17, 0, 2, 2),
    ("Demo Study Room C1", 1, 14, 0, 2, 2),
    ("Demo Study Room C1", 2, 9, 30, 2, 0),
    ("Demo Study Room C2", 0, 12, 30, 1, 0),
    ("Demo Group Room 1", 0, 13, 30, 2, 1),
    ("Demo Group Room 2", 1, 11, 0, 2, 2),
    ("Demo Meeting Nook 1", 0, 14, 30, 2, 0),
]


def _local_start(day_offset: int, hour: int, minute: int, today) -> datetime:
    return datetime.combine(
        today + timedelta(days=day_offset), time(hour, minute), CAMPUS_TIME_ZONE
    )


def _place_demo_session(booking: RoomBooking, room: StudyRoom, host) -> None:
    """Give a demo booking its study session (a booked slot is one), hosted and joined by the demo
    student, and keep the session's time and place the same as the booking's. Never duplicates."""
    event = booking.event
    if event is None:
        event = Event.objects.create(
            club=None,
            created_by=host,
            title=f"Demo: {room.name} study session"[:80],
            description="Demo reservation (not an official booking).",
            event_type=Event.EventType.STUDY_GROUP,
            building=room.building,
            location_detail=room_location(room),
            start_time=booking.start_time,
            end_time=booking.end_time,
            capacity=room.capacity,
            waitlist_cap=0,
        )
        EventRegistration.objects.get_or_create(
            user=host, event=event, defaults={"status": EventRegistration.Status.REGISTERED}
        )
        booking.event = event
        booking.save(update_fields=["event"])
    elif (event.start_time, event.end_time) != (booking.start_time, booking.end_time):
        event.start_time, event.end_time = booking.start_time, booking.end_time
        event.save()  # also restarts the reminders for the new time


def seed_study_rooms(command, users: dict, now=None) -> None:
    """Create or update the demo rooms, then put the demo bookings on today and the days after.
    ``users`` maps the seed's test usernames to users; the bookings are spread over the first three
    (fewer if the seed has fewer). A building the seed does not have is skipped and said so."""
    now = now or timezone.now()
    today = now.astimezone(CAMPUS_TIME_ZONE).date()
    buildings = {b.name: b for b in Building.objects.filter(name__in={r[0] for r in DEMO_ROOMS})}
    rooms = {}
    for building_name, name, floor, capacity, amenities in DEMO_ROOMS:
        building = buildings.get(building_name)
        if building is None:
            command.stdout.write(f"  [rooms] no building called {building_name}; skipped {name}")
            continue
        room, created = StudyRoom.objects.update_or_create(
            building=building,
            name=name,
            defaults={
                "floor": floor,
                "capacity": capacity,
                "amenities": amenities,
                "is_active": True,
                "is_demo": True,
            },
        )
        rooms[name] = room
        command.stdout.write(f"  [rooms] {'created' if created else 'ok'} {room}")

    students = [users[name] for name in sorted(users)][:3]
    if not students:
        command.stdout.write("  [rooms] no demo students; no demo bookings")
        return
    length = timedelta(minutes=ROOM_SLOT_MINUTES)
    for room_name, day_offset, hour, minute, slots, student_index in DEMO_BOOKINGS:
        room = rooms.get(room_name)
        if room is None:
            continue
        student = students[student_index % len(students)]
        start = _local_start(day_offset, hour, minute, today)
        end = start + slots * length
        # Same room, student and local time of day as an earlier run: that row, moved to today's
        # date. Time of day is compared in campus time, so it survives a daylight-saving change.
        existing = next(
            (
                booking
                for booking in RoomBooking.objects.filter(
                    room=room, user=student, is_demo=True, status=RoomBooking.Status.CONFIRMED
                )
                if booking.start_time.astimezone(CAMPUS_TIME_ZONE).time() == time(hour, minute)
            ),
            None,
        )
        taken = RoomBooking.objects.filter(
            room=room,
            status=RoomBooking.Status.CONFIRMED,
            start_time__lt=end,
            end_time__gt=start,
        ).exclude(pk=getattr(existing, "pk", None))
        if taken.exists():
            # A student booked this demo room at that time. Theirs stays; the seed must never fail
            # a deploy on the database's no-overlap rule.
            command.stdout.write(f"  [rooms] {room_name} is booked at {start:%a %H:%M}; skipped")
            continue
        if existing is None:
            existing = RoomBooking.objects.create(
                room=room, user=student, start_time=start, end_time=end, is_demo=True
            )
        elif (existing.start_time, existing.end_time) != (start, end):
            existing.start_time, existing.end_time = start, end
            existing.save(update_fields=["start_time", "end_time"])
        _place_demo_session(existing, room, student)
    command.stdout.write(f"  [rooms] {len(DEMO_BOOKINGS)} demo booking(s) placed from {today}")

"""The limits on booking a study room (Phase 16), in one place so the service, the pages and the
docs all read the same numbers."""

from datetime import time

ROOM_SLOT_MINUTES = 30
ROOM_MAX_SLOTS = 2  # one booking is one or two consecutive slots: at most one hour
ROOM_MAX_ADVANCE_DAYS = 14
ROOM_MAX_ACTIVE_BOOKINGS = 3  # confirmed bookings that have not ended, per student
ROOM_REMINDER_LEAD_MINUTES = 30
ROOM_SESSION_TITLE_MAX = 80  # the host may rename a room's session, up to this many characters

# Used only for a building whose hours cannot be found (no door-access windows and no typical
# open/close times). The pages label the slots "Placeholder hours" whenever these apply.
ROOM_PLACEHOLDER_OPEN = time(9, 0)
ROOM_PLACEHOLDER_CLOSE = time(17, 0)
ROOM_PLACEHOLDER_LABEL = "Placeholder hours"

DEMO_RESERVATION_LABEL = "Demo reservation (not an official booking)"
DEMO_ROOMS_NOTE = (
    "Demo rooms are placeholders, not the library's real inventory. "
    "Campus Compass does not connect to the library's reservation system."
)

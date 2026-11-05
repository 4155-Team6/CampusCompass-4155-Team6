"""Add-to-calendar output for an Event (Phase 11 task 5, Group A).

``event_ics`` writes a one-event iCalendar (RFC 5545) file by hand: one
VEVENT needs no library, and a new dependency was ruled out. All times are
UTC (``...Z``), so no VTIMEZONE block is needed and daylight saving is
correct by construction. ``google_calendar_url`` builds the "Add to Google
Calendar" link.

Nothing here reads a user: no ORGANIZER, attendee or email address is ever
written, because the file is downloadable by anyone who can see the event.

Every function expects the event's ``club`` and ``building`` to be loaded
(``events.visible_events_for`` already ``select_related``s both), so a page of
events adds no queries.
"""

import datetime
from urllib.parse import quote

from django.urls import reverse
from django.utils import timezone

from .models import Event

PRODID = "-//Campus Compass//Events//EN"
# RFC 5545 section 3.1: content lines are at most 75 octets, excluding CRLF.
MAX_LINE_OCTETS = 75
GOOGLE_DETAILS_MAX_CHARS = 1000


def _utc_stamp(moment: datetime.datetime) -> str:
    """``YYYYMMDDTHHMMSSZ`` for an aware datetime."""
    return moment.astimezone(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")


def _escape_text(value: str) -> str:
    """Escape a TEXT value: backslash, semicolon, comma and newlines.

    Newline-like characters (CR, NEL, U+2028, U+2029) become the escaped
    newline; every other control character (C0 except TAB, DEL, C1) is
    dropped, because a stray one would corrupt the line structure of the file
    or be read as a line break by some parsers.
    """
    for line_break in ("\r\n", "\r", "\x85", "\u2028", "\u2029"):
        value = value.replace(line_break, "\n")
    value = "".join(
        ch for ch in value if ch == "\n" or ch == "\t" or (ch >= " " and not "\x7f" <= ch <= "\x9f")
    )
    value = value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    return value.replace("\n", "\\n")


def _fold(line: str) -> str:
    """Fold one content line at 75 octets, continuing with CRLF + one space.

    Splits on character boundaries so a multi-byte UTF-8 character is never
    cut in half. Continuation lines carry their leading space inside the
    75-octet budget.
    """
    pieces = []
    current = ""
    current_octets = 0
    budget = MAX_LINE_OCTETS
    for ch in line:
        size = len(ch.encode("utf-8"))
        if current_octets + size > budget:
            pieces.append(current)
            current, current_octets, budget = "", 0, MAX_LINE_OCTETS - 1
        current += ch
        current_octets += size
    pieces.append(current)
    return "\r\n ".join(pieces)


def fold_lines(lines) -> str:
    """The content lines folded and joined with CRLF, as a finished ``.ics`` body."""
    return "".join(_fold(line) + "\r\n" for line in lines)


def _has_valid_end(event: Event) -> bool:
    """False when the end is missing or not after the start. The model does
    not forbid that (a follow-up for the owner), and a DTEND before DTSTART
    makes calendar apps reject or misplace the event, so it is left out."""
    return event.end_time is not None and event.end_time > event.start_time


def _location(event: Event) -> str:
    parts = [event.building.name if event.building_id else "", event.location_detail]
    place = ", ".join(part for part in parts if part)
    return place or event.external_link


def _host_line(event: Event) -> str:
    return f"Hosted by {event.club.name}" if event.club_id else "Study session"


def event_sequence(event: Event) -> int:
    """The event's SEQUENCE: its ``modified_at`` as a whole number of seconds (0 when it never
    changed after creation). It rises every time the time, place or status changes (``Event.save``
    makes each change at least a second later than the last), which is how calendar apps know an
    entry is newer. A cancelled event is never 0, so the cancellation outranks the entry a calendar
    app already holds even if the cancel was recorded without a timestamp."""
    sequence = int(event.modified_at.timestamp()) if event.modified_at else 0
    return max(sequence, 1) if event.status == Event.Status.CANCELLED else sequence


def vevent_lines(event: Event, *, event_url: str, now=None, moment_line=None) -> list:
    """The unfolded lines of one VEVENT. ``moment_line(name, moment)`` writes DTSTART/DTEND (default:
    UTC ``...Z``). Shared by the one-event download and the subscription feed so the two describe an
    event, and its UID, identically.

    DTSTAMP and LAST-MODIFIED are when the event last changed (``modified_at``, else ``created_at``),
    not when the file was made, so two fetches of an unchanged event are identical. ``now`` is only
    the fallback for an event with neither."""
    moment_line = moment_line or (lambda name, moment: f"{name}:{_utc_stamp(moment)}")
    description_parts = [event.description, _host_line(event)]
    if event.external_link:
        description_parts.append(event.external_link)
    status = "CANCELLED" if event.status == Event.Status.CANCELLED else "CONFIRMED"
    stamp = _utc_stamp(event.modified_at or event.created_at or now or timezone.now())
    return [
        "BEGIN:VEVENT",
        f"UID:event-{event.pk}@campus-compass",
        f"DTSTAMP:{stamp}",
        f"LAST-MODIFIED:{stamp}",
        moment_line("DTSTART", event.start_time),
        *([moment_line("DTEND", event.end_time)] if _has_valid_end(event) else []),
        f"SUMMARY:{_escape_text(event.title)}",
        f"LOCATION:{_escape_text(_location(event))}",
        f"DESCRIPTION:{_escape_text(chr(10).join(p for p in description_parts if p))}",
        f"URL:{event_url}",
        f"STATUS:{status}",
        f"SEQUENCE:{event_sequence(event)}",
        "END:VEVENT",
    ]


def event_ics(event: Event, *, event_url: str, now=None) -> str:
    """The event as a complete ``.ics`` file (CRLF line endings).

    ``event_url`` is the absolute event_detail URL. ``now`` (default: the
    current time) is the DTSTAMP, injectable for tests. The UID is derived
    from the event's primary key, so importing the file again updates the
    calendar entry instead of duplicating it. A club-less study session is
    fine: the host line becomes "Study session".
    """
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:{PRODID}",
        "CALSCALE:GREGORIAN",
        *vevent_lines(event, event_url=event_url, now=now),
        "END:VCALENDAR",
    ]
    return fold_lines(lines)


def google_calendar_url(event: Event, *, event_url: str) -> str:
    """An "Add to Google Calendar" link for the event.

    ``details`` is the description followed by the absolute event URL, cut
    to GOOGLE_DETAILS_MAX_CHARS so the link stays a usable length; the URL
    is kept and the description is what gets shortened.
    """
    suffix = f"\n\n{event_url}"
    details = event.description[: max(GOOGLE_DETAILS_MAX_CHARS - len(suffix), 0)] + suffix
    details = details[:GOOGLE_DETAILS_MAX_CHARS]
    end = event.end_time if _has_valid_end(event) else event.start_time
    params = [
        ("action", "TEMPLATE"),
        ("text", event.title),
        ("dates", f"{_utc_stamp(event.start_time)}/{_utc_stamp(end)}"),
        ("details", details),
        ("location", _location(event)),
    ]
    query = "&".join(f"{key}={quote(value, safe='')}" for key, value in params)
    return f"https://calendar.google.com/calendar/render?{query}"


def add_to_calendar_links(event: Event, *, request) -> dict:
    """``{"ics_url", "google_url"}``, both absolute, for templates and JSON.

    Performs no queries as long as the event's club and building are loaded.
    """
    event_url = request.build_absolute_uri(reverse("event_detail", args=[event.pk]))
    return {
        "ics_url": request.build_absolute_uri(reverse("event_ics", args=[event.pk])),
        "google_url": google_calendar_url(event, event_url=event_url),
    }

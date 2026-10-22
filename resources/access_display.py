"""Read-side helper for showing building door access (Phase 13 task 5, Group B).

Group A's ``resources/access.py`` owns the rules: ``access_now`` decides
whether a building is ``open``, ``id_required`` or ``restricted`` right now,
whether that changes within 30 minutes, and which of today's windows apply
after the holiday / break / term precedence. This module never re-decides
any of that. It only turns an ``AccessStatus`` into the words the map pins,
the building panel, resource popups and the detail pages show, so the copy
lives in one place and can be tested without a browser — the same split as
``parking_display.py`` for Phase 8.

The plan's wording rules (docs/pipeline/shared/01-plan.md, Phase 13):
- it is door access, labelled "Access", never "Hours";
- an ``id_required`` building reads "49er ID required", never "closed";
- the example status line is "Open to all until 7:30pm, 49er ID until 10pm",
  plus a changes-soon label.

A building whose status comes from its ``typical_open_time`` /
``typical_close_time`` fallback (``basis == "typical_hours"``) gets the level
only, with no clock times: students are never shown those structured fields
(owner rule kept from Phase 4/5A; Phase 13 keeps them only "as a fallback"
and does not say to display them).
"""

from datetime import datetime, time, timedelta

from .access import ACCESS_CHANGE_SOON_MINUTES, CAMPUS_TIME_ZONE, ID_REQUIRED, OPEN, RESTRICTED

UNKNOWN = "unknown"

# Short labels, for the pill and the first segment of the status line.
LEVEL_LABELS = {
    OPEN: "Open to all",
    ID_REQUIRED: "49er ID required",
    RESTRICTED: "Restricted",
}
# Later segments of the status line, as in the plan's example
# "Open to all until 7:30pm, 49er ID until 10pm".
LATER_SEGMENT_LABELS = {OPEN: "open to all", ID_REQUIRED: "49er ID"}
# What the level becomes, for the changes-soon label.
NEXT_LEVEL_LABELS = {OPEN: "open to all", ID_REQUIRED: "49er ID required", RESTRICTED: "restricted"}

NOT_PUBLISHED_LABEL = "Access schedule not published"
UNKNOWN_LABEL = "Access not listed"
TYPICAL_HOURS_CONTEXT = "From typical hours; no published access schedule."
UNCONFIRMED_CONTEXT = "assumed: the access page does not confirm this break"

# access.py uses 23:59:59 to mean "to the end of the day".
_END_OF_DAY = time(23, 59, 59)


def format_clock(moment: time) -> str:
    """``time(19, 30)`` -> "7:30pm", ``time(22)`` -> "10pm", and midnight
    (00:00 or access.py's 23:59:59 end-of-day) -> "midnight"."""
    if moment in (time.min, _END_OF_DAY):
        return "midnight"
    hour = moment.hour % 12 or 12
    suffix = "am" if moment.hour < 12 else "pm"
    minutes = f":{moment.minute:02d}" if moment.minute else ""
    return f"{hour}{minutes}{suffix}"


def format_change(moment: datetime, now: datetime) -> str:
    """A next-change instant relative to ``now``, both in campus time:
    "7:30pm" today, "7am tomorrow", otherwise "7am Mon"."""
    local = moment.astimezone(CAMPUS_TIME_ZONE)
    today = now.astimezone(CAMPUS_TIME_ZONE).date()
    clock = format_clock(local.time())
    if local.date() == today:
        return clock
    if local.date() == today + timedelta(days=1):
        return f"{clock} tomorrow"
    return f"{clock} {local:%a}"


def _segments(status, moment: time) -> list[list] | None:
    """The run of open / ID-required spans from ``moment`` to the next
    restricted time today, as ``[level, end]`` pairs with adjacent equal
    levels merged. None when ``moment`` is in none of today's windows."""
    spans = sorted(status.today_windows, key=lambda span: span.start)
    index = next(
        (i for i, span in enumerate(spans) if span.start <= moment < span.end),
        None,
    )
    if index is None:
        return None
    segments = [[spans[index].level, spans[index].end]]
    for span in spans[index + 1 :]:
        if span.start != segments[-1][1] or span.level not in LATER_SEGMENT_LABELS:
            break
        if span.level == segments[-1][0]:
            segments[-1][1] = span.end
        else:
            segments.append([span.level, span.end])
    return segments


def _status_text(status, now: datetime) -> str:
    """The status line for a building with published (or own-page) windows,
    e.g. "Open to all until 7:30pm, 49er ID until 10pm"."""
    label = LEVEL_LABELS[status.level]
    if status.level == RESTRICTED:
        if status.next_change_at is None:
            return label
        then = NEXT_LEVEL_LABELS.get(status.next_level, "")
        return f"{label} until {format_change(status.next_change_at, now)}, then {then}"

    segments = _segments(status, now.astimezone(CAMPUS_TIME_ZONE).time())
    if not segments or segments[0][0] != status.level:
        # Not inside one of today's windows (should not happen for a
        # non-restricted level): fall back to the next change alone.
        if status.next_change_at is None:
            return label
        return f"{label} until {format_change(status.next_change_at, now)}"

    if len(segments) == 1 and segments[0][1] == _END_OF_DAY:
        # Runs to midnight: the real end may be tomorrow or later.
        if status.next_change_at is None:
            return label
        return f"{label} until {format_change(status.next_change_at, now)}"

    parts = []
    for i, (level, end) in enumerate(segments):
        name = label if i == 0 else LATER_SEGMENT_LABELS[level]
        parts.append(f"{name} until {format_clock(end)}")
    return ", ".join(parts)


def _context(status) -> str:
    """Which schedule the answer came from, when it is not the regular term."""
    if status.basis == "holiday":
        name = status.period_name or "University holiday"
        return f"{name}: every building is restricted."
    if status.basis == "break":
        name = status.period_name or "Break"
        if status.unconfirmed:
            return f"{name} schedule ({UNCONFIRMED_CONTEXT})."
        return f"{name} schedule."
    if status.basis == "typical_hours":
        return TYPICAL_HOURS_CONTEXT
    return ""


def access_display(status, *, at: datetime, schedule_status: str = UNKNOWN) -> dict:
    """What the map and detail pages show for one building's ``AccessStatus``.

    ``status`` is ``access.access_now(building, at)`` for the same aware
    ``at``; ``schedule_status`` is the building's ``access_schedule_status``
    (it picks the wording for a building with no known access).

    Returns a dict with:
    - ``level``: "open", "id_required", "restricted" or "unknown";
    - ``label``: the short pill text ("Open to all", "49er ID required",
      "Restricted", "Access schedule not published" or "Access not listed");
    - ``text``: the full status line, e.g. "Open to all until 7:30pm, 49er ID
      until 10pm"; equal to ``label`` when there is nothing to add (and always
      for the typical-hours fallback, which shows no times);
    - ``changes_soon`` and ``changes_soon_text`` (e.g. "Changes soon: 49er ID
      required from 7:30pm"; "" when not changing soon);
    - ``context``: holiday / break / typical-hours explanation, or "";
    - ``note``: the active window's note (e.g. "closed noon to 1pm"), or "".
    """
    if status.level is None:
        label = NOT_PUBLISHED_LABEL if schedule_status == "not_published" else UNKNOWN_LABEL
        return {
            "level": UNKNOWN,
            "label": label,
            "text": label,
            "changes_soon": False,
            "changes_soon_text": "",
            "context": "",
            "note": "",
        }

    typical = status.basis == "typical_hours"
    label = LEVEL_LABELS[status.level]
    text = label if typical else _status_text(status, at)

    changes_soon_text = ""
    if status.changes_soon and status.next_level in NEXT_LEVEL_LABELS:
        becomes = NEXT_LEVEL_LABELS[status.next_level]
        if typical:
            changes_soon_text = (
                f"Changes soon: {becomes} within {ACCESS_CHANGE_SOON_MINUTES} minutes"
            )
        else:
            changes_soon_text = (
                f"Changes soon: {becomes} from {format_change(status.next_change_at, at)}"
            )

    return {
        "level": status.level,
        "label": label,
        "text": text,
        "changes_soon": bool(changes_soon_text),
        "changes_soon_text": changes_soon_text,
        "context": _context(status),
        "note": status.note,
    }

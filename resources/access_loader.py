"""Load building access windows and calendar periods (Phase 13 task 1, Group C).

``load_access_schedule`` takes the rows in ``resources/access_schedule_data.py`` and writes
what ``resources/access.py`` reads: ``BuildingAccessWindow`` rows per building and
``CalendarPeriod`` rows for every building. The seed's access step calls it.

It only ever adds. A building that already has windows of a schedule type is left alone for
that type, a calendar period that already exists (same name and dates) is never touched, and
nothing is deleted, so an admin's edits survive every re-run and a second run creates nothing.

Rows are matched to buildings by name, never by guesswork: the seed name exactly (ignoring
case), then the page name, then ``BUILDING_NAME_ALIASES``. A row that matches no building is
listed and skipped; no building or resource is created for it. A row that fails validation is
skipped and listed too. The whole load is one transaction.

Door access, not service hours: only open and id_required windows are loaded; any time not
covered is restricted (see the data file's header).
"""

from datetime import date, time

from django.db import transaction

from resources.models import (
    FACILITY_HOURS_NOTE_MAX,
    Building,
    BuildingAccessWindow,
    CalendarPeriod,
)

FACILITY_STATUSES = {
    Building.AccessScheduleStatus.OWN_PAGE,
    Building.AccessScheduleStatus.NOT_PUBLISHED,
}
LEVELS = {BuildingAccessWindow.AccessLevel.OPEN, BuildingAccessWindow.AccessLevel.ID_REQUIRED}
SCHEDULE_TYPES = {
    "term": BuildingAccessWindow.ScheduleType.TERM,
    "break": BuildingAccessWindow.ScheduleType.BREAK,
}
PUBLISHED = Building.AccessScheduleStatus.PUBLISHED
# What a data row may say about its building; "unknown" is the absence of a status.
ROW_STATUSES = {
    PUBLISHED,
    Building.AccessScheduleStatus.OWN_PAGE,
    Building.AccessScheduleStatus.NOT_PUBLISHED,
}

# How the access page writes a name that the seed spells differently. Only these known
# differences; anything else that does not match is reported, not guessed.
BUILDING_NAME_ALIASES = {
    "bioinformatics building": "Bioinformatics",
    "honeywell innovation hub (formerly burson building)": "Honeywell Innovation Hub",
    "housing and residence life": "Housing & Residence Life",
    "king building": "King",
    "reese building": "Reese",
    "rowe arts building": "Rowe",
}

_DAY_TYPES = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
_WEEKDAYS = frozenset(range(5))
_WEEKEND = frozenset({5, 6})
_ALL_DAYS = _WEEKDAYS | _WEEKEND
_NOTE_MAX = BuildingAccessWindow._meta.get_field("note").max_length


class _BadRow(Exception):
    """A row that cannot be loaded; the message says why, in words for the seed's output."""


def _parse_clock(value, label):
    try:
        hours, minutes = str(value).split(":")
        if len(hours) != 2 or len(minutes) != 2:
            raise ValueError
        return time(int(hours), int(minutes))
    except (ValueError, TypeError):
        raise _BadRow(f"{label} {value!r} is not an HH:MM time") from None


def _validated_windows(rows):
    """``rows`` as ``[(frozenset(days), start, end, level, note)]``, or raise ``_BadRow``.

    Also rejects two windows that overlap on the same weekday (half-open, so back-to-back
    windows are fine), the same rule ``BuildingAccessWindow.clean`` applies in the admin.
    """
    checked = []
    for row in rows:
        days = row.get("days")
        if not isinstance(days, list | tuple) or not days:
            raise _BadRow("a window has no days")
        if any(isinstance(d, bool) or not isinstance(d, int) or not 0 <= d <= 6 for d in days):
            raise _BadRow(f"weekday numbers must be 0 (Monday) to 6 (Sunday), got {list(days)}")
        start = _parse_clock(row.get("start"), "start")
        end = _parse_clock(row.get("end"), "end")
        if start >= end:
            raise _BadRow(f"a window opens at {row['start']} but closes at {row['end']}")
        if row.get("level") not in LEVELS:
            raise _BadRow(f"level {row.get('level')!r} is not open or id_required")
        note = row.get("note") or ""
        if len(note) > _NOTE_MAX:
            raise _BadRow(f"a note is longer than {_NOTE_MAX} characters")
        checked.append((frozenset(days), start, end, row["level"], note))
    for i, (days_a, start_a, end_a, *_rest) in enumerate(checked):
        for days_b, start_b, end_b, *_rest_b in checked[i + 1 :]:
            if days_a & days_b and start_a < end_b and start_b < end_a:
                raise _BadRow("two windows overlap on the same day")
    return checked


def _day_types_for(days, grouped):
    """The ``day_type`` values that stand for ``days``.

    A specific day outranks the weekday / weekend group in ``access.py``, so a schedule
    either uses groups throughout (every window is Mon-Fri, Sat-Sun or every day) or one
    row per day throughout; mixing them would let a one-day row hide the group's windows.
    """
    if not grouped:
        return [_DAY_TYPES[d] for d in sorted(days)]
    types = []
    if days >= _WEEKDAYS:
        types.append("weekday")
    if days >= _WEEKEND:
        types.append("weekend")
    return types


def _schedule_rows(windows):
    """Rows to create for one building and one schedule type: ``[(day_type, start, end,
    level, note)]``."""
    grouped = all(days in (_WEEKDAYS, _WEEKEND, _ALL_DAYS) for days, *_rest in windows)
    return [
        (day_type, start, end, level, note)
        for days, start, end, level, note in windows
        for day_type in _day_types_for(days, grouped)
    ]


def _find_building(row):
    """``(building, None)`` or ``(None, reason)``. Exact name ignoring case, then aliases."""
    seed_name = (row.get("seed_name") or "").strip()
    page_name = (row.get("page_name") or "").strip()
    if not seed_name:
        return None, "not in the seed (no seed name)"
    candidates = [seed_name, page_name, BUILDING_NAME_ALIASES.get(page_name.lower(), "")]
    for name in filter(None, candidates):
        found = list(Building.objects.filter(name__iexact=name)[:2])
        if len(found) > 1:
            return None, f"{len(found)} buildings are named {name!r}"
        if found:
            return found[0], None
    return None, "no building with that name"


def _check_period(row):
    """The ``CalendarPeriod`` fields for ``row``, or raise ``_BadRow``."""
    name = (row.get("name") or "").strip()
    if not name or len(name) > CalendarPeriod._meta.get_field("name").max_length:
        raise _BadRow("a period needs a name of at most 200 characters")
    if row.get("kind") not in {kind for kind, _label in CalendarPeriod.Kind.choices}:
        raise _BadRow(f"kind {row.get('kind')!r} is not holiday or break")
    try:
        start, end = date.fromisoformat(row["start"]), date.fromisoformat(row["end"])
    except (KeyError, ValueError, TypeError):
        raise _BadRow("start and end must be YYYY-MM-DD dates") from None
    if end < start:
        raise _BadRow("a period ends before it starts")
    source = row.get("source") or ""
    if len(source) > CalendarPeriod._meta.get_field("source").max_length:
        raise _BadRow("a source is longer than 300 characters")
    return {
        "name": name,
        "kind": row["kind"],
        "start_date": start,
        "end_date": end,
        "source": source,
        "unconfirmed": not row.get("confirmed_for_access", True),
    }


def _add_windows(building, schedule_type, windows):
    """Create ``windows`` (validated) for one building and schedule type unless it already has
    some of that type. Returns ``(created, already_there)``."""
    existing = BuildingAccessWindow.objects.filter(building=building, schedule_type=schedule_type)
    if existing.exists():
        # Already loaded, or edited by an admin: left exactly as it is.
        return 0, existing.count()
    created = BuildingAccessWindow.objects.bulk_create(
        BuildingAccessWindow(
            building=building,
            schedule_type=schedule_type,
            day_type=day_type,
            start_time=start,
            end_time=end,
            access_level=level,
            note=note,
        )
        for day_type, start, end, level, note in _schedule_rows(windows)
    )
    return len(created), 0


def _check_facility_row(row):
    """Raise ``_BadRow`` unless ``row`` (a FACILITY_HOURS entry) can be loaded."""
    if row.get("status") not in FACILITY_STATUSES:
        raise _BadRow(f"status {row.get('status')!r} is not one of {sorted(FACILITY_STATUSES)}")
    note = row.get("note")
    if note is not None and len(note) > FACILITY_HOURS_NOTE_MAX:
        raise _BadRow(f"the note is longer than {FACILITY_HOURS_NOTE_MAX} characters")
    source = row.get("source_url") or ""
    if source and not source.startswith(("https://", "http://")):
        raise _BadRow("source_url must be a web address")
    if row["status"] == Building.AccessScheduleStatus.OWN_PAGE and not note:
        raise _BadRow("own_page needs the hours text in note")


def _record_facility(building, row):
    """Set status, source and note from a FACILITY_HOURS entry, each only while it is still
    unknown or empty, so an admin's value for any of them is never overwritten. Returns
    ``(status_set, note_set)``."""
    changed = []
    status_set = building.access_schedule_status == Building.AccessScheduleStatus.UNKNOWN
    if status_set:
        building.access_schedule_status = row["status"]
        building.access_source_url = row.get("source_url") or ""
        changed += ["access_schedule_status", "access_source_url"]
    note_set = bool(row.get("note")) and not building.facility_hours_note
    if note_set:
        building.facility_hours_note = row["note"]
        changed.append("facility_hours_note")
    if changed:
        building.save(update_fields=changed)
    return status_set, note_set


def load_access_schedule(
    *, schedules, periods, source_url, retrieved_on, facility_hours=(), stdout=None
):
    """Load ``schedules`` (ACCESS_SCHEDULES-shaped) and ``periods`` (CALENDAR_PERIODS-shaped).

    ``facility_hours`` (FACILITY_HOURS-shaped, optional) records, for buildings that are not on
    the access page, where their hours come from: a status (own_page or not_published), the
    facility's own hours as text in ``facility_hours_note`` (never as windows), and, for
    entries with ``door_access``, ordinary windows. ``retrieved_on`` is a ``datetime.date``. A row may carry ``schedule_status`` (``own_page``
    or ``not_published``, default ``published``) and ``source_url`` (default ``source_url``).
    Returns a one-line summary: windows and periods created, buildings matched and skipped
    (with the names), rows skipped as invalid. The same detail goes to ``stdout`` line by line.
    """

    facility_hours = list(facility_hours)

    def say(message):
        if stdout is not None:
            stdout.write(f"  access schedule: {message}")

    windows_created = windows_kept = periods_created = periods_kept = 0
    matched = 0
    unmatched, invalid = [], []
    facility_updated = facility_statuses = facility_notes = facility_windows = 0
    facility_unmatched = []

    with transaction.atomic():
        for row in schedules:
            label = row.get("page_name") or row.get("seed_name") or "(unnamed row)"
            building, reason = _find_building(row)
            if building is None:
                unmatched.append(label)
                say(f"unmatched, not created: {label} ({reason})")
                continue
            if row.get("schedule_status", PUBLISHED) not in ROW_STATUSES:
                invalid.append(label)
                say(
                    f"skipped {label}: schedule_status {row['schedule_status']!r} is not one of {sorted(ROW_STATUSES)}"
                )
                continue
            matched += 1
            loaded_any = False
            for key, schedule_type in SCHEDULE_TYPES.items():
                try:
                    windows = _validated_windows(row.get(key) or [])
                except _BadRow as error:
                    invalid.append(f"{label} {key}")
                    say(f"skipped {label} ({key} schedule): {error}")
                    continue
                if not windows:
                    continue
                created, kept = _add_windows(building, schedule_type, windows)
                windows_created += created
                windows_kept += kept
                loaded_any = True
            if loaded_any or building.access_windows.exists():
                _record_source(building, row, source_url, retrieved_on)

        for row in facility_hours:
            label = row.get("seed_name") or "(unnamed entry)"
            building, reason = _find_building({"seed_name": row.get("seed_name"), "page_name": ""})
            if building is None:
                facility_unmatched.append(label)
                say(f"facility hours unmatched, not created: {label} ({reason})")
                continue
            try:
                _check_facility_row(row)
                door = {
                    key: _validated_windows(windows)
                    for key, windows in (row.get("door_access") or {}).items()
                    if key in SCHEDULE_TYPES
                }
            except _BadRow as error:
                invalid.append(f"facility hours {label}")
                say(f"skipped facility hours for {label}: {error}")
                continue
            for key, windows in door.items():
                created, _kept = _add_windows(building, SCHEDULE_TYPES[key], windows)
                facility_windows += created
            status_set, note_set = _record_facility(building, row)
            facility_statuses += status_set
            facility_notes += note_set
            facility_updated += bool(status_set or note_set)

        for row in periods:
            try:
                fields = _check_period(row)
            except _BadRow as error:
                invalid.append(f"period {row.get('name')!r}")
                say(f"skipped period {row.get('name')!r}: {error}")
                continue
            _period, created = CalendarPeriod.objects.get_or_create(
                name=fields["name"],
                start_date=fields["start_date"],
                end_date=fields["end_date"],
                defaults={
                    "kind": fields["kind"],
                    "source": fields["source"],
                    "unconfirmed": fields["unconfirmed"],
                },
            )
            periods_created += created
            periods_kept += not created

    parts = [
        f"{windows_created} windows created ({windows_kept} already there)",
        f"{periods_created} periods created ({periods_kept} already there)",
        f"{matched} buildings matched",
        f"{len(unmatched)} skipped" + (f" ({', '.join(unmatched)})" if unmatched else ""),
    ]
    if facility_hours:
        parts.append(
            f"facility hours: {facility_updated} buildings updated ({facility_statuses} statuses, "
            f"{facility_notes} notes, {facility_windows} door-access windows created)"
            + (
                f", {len(facility_unmatched)} unmatched ({', '.join(facility_unmatched)})"
                if facility_unmatched
                else ""
            )
        )
    if invalid:
        parts.append(f"{len(invalid)} invalid rows skipped ({', '.join(invalid)})")
    return "; ".join(parts)


def _record_source(building, row, source_url, retrieved_on):
    """Mark ``building`` as having a published schedule, unless an admin already set a status.

    Only a building still on ``unknown`` is touched: its status, source URL and retrieval date
    are set together, so an admin's own value for any of them is never overwritten.
    """
    if building.access_schedule_status != Building.AccessScheduleStatus.UNKNOWN:
        return
    building.access_schedule_status = row.get("schedule_status", PUBLISHED)
    building.access_source_url = row.get("source_url") or source_url
    building.access_retrieved_on = retrieved_on
    building.save(
        update_fields=["access_schedule_status", "access_source_url", "access_retrieved_on"]
    )

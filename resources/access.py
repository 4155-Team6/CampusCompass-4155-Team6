"""Building door access: "can I get in right now, and does that change soon"
(Phase 13 tasks 3-4, Group A).

Domain logic only: no request, template or view imports. Answers come from the
admin-editable ``BuildingAccessWindow`` and ``CalendarPeriod`` rows, read fresh
on every call, so an admin edit takes effect on the next request with no
deploy and no cache to invalidate.

This is door access, not staffed service hours. ``access_now`` never invents
an answer it has no data for: a building with neither windows nor complete
typical hours has ``level=None`` ("unknown"), not ``restricted``, so ranking
applies no closed penalty to it.

Precedence on a local (America/New_York) date: a ``holiday`` period beats a
``break`` period beats the regular term. Intervals are half-open
``[start, end)``; time that no window covers is ``restricted``.
"""

from datetime import UTC, date, datetime, time, timedelta
from typing import NamedTuple
from zoneinfo import ZoneInfo

from django.utils import timezone

from .models import BuildingAccessWindow, CalendarPeriod

CAMPUS_TIME_ZONE = ZoneInfo("America/New_York")

ACCESS_CHANGE_SOON_MINUTES = 30  # master plan: "within 30 minutes"
ACCESS_LOOKAHEAD_DAYS = 7  # how far to search for next_change_at
# Decision D5: a break the registrar names but the access page does not
# confirm is applied and flagged ``unconfirmed``. False treats it as term.
APPLY_UNCONFIRMED_PERIODS = True

OPEN = BuildingAccessWindow.AccessLevel.OPEN.value
ID_REQUIRED = BuildingAccessWindow.AccessLevel.ID_REQUIRED.value
RESTRICTED = BuildingAccessWindow.AccessLevel.RESTRICTED.value

_END_OF_DAY = time(23, 59, 59)
_DAY_TYPES = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


class AccessSpan(NamedTuple):
    """One span of the local day with a known level. ``end`` is exclusive,
    except that 23:59:59 stands for the end of the day."""

    start: time
    end: time
    level: str
    note: str


class AccessStatus(NamedTuple):
    """The answer to "can I get in at ``at``".

    ``level`` is "open", "id_required", "restricted", or None when the
    building's access is unknown. ``next_change_at`` is the first aware
    instant (within ACCESS_LOOKAHEAD_DAYS) at which the level differs from
    ``level``; it and ``next_level`` are None for an unknown building.
    ``basis`` is "holiday", "break", "term", "typical_hours" or "unknown".
    ``today_windows`` are the local day's open / id_required spans after
    precedence (empty on a holiday or an all-restricted day).
    """

    level: str | None
    changes_soon: bool
    next_change_at: datetime | None
    next_level: str | None
    basis: str
    unconfirmed: bool
    period_name: str
    note: str
    today_windows: list[AccessSpan]


class AccessSnapshot(NamedTuple):
    """Everything ``access_now`` needs for a set of buildings, loaded once.

    Covers local dates ``first_date`` to ``last_date`` inclusive. ``windows``
    maps building id -> schedule type -> day type -> spans.
    """

    first_date: date
    last_date: date
    periods: tuple
    windows: dict
    building_ids: frozenset | None


class _DayPlan(NamedTuple):
    """How access works for one building on one local date."""

    mode: str  # "windows" | "typical" | "restricted" | "unknown"
    basis: str
    unconfirmed: bool
    period_name: str
    spans: list
    opens: time | None
    closes: time | None


def inside_typical_hours(opens: time, closes: time, moment: time) -> bool:
    """True when ``moment`` is inside a daily open/close pair.

    Equal times mean open around the clock. A close earlier than the open
    means the hours run past midnight. Shared with ``ranking.is_closed`` so
    there is one implementation of this rule.
    """
    if opens == closes:
        return True
    if opens < closes:
        return opens <= moment < closes
    return moment >= opens or moment < closes


def _localize(at: datetime | None) -> datetime:
    """``at`` (default now) as an aware America/New_York datetime."""
    if at is None:
        at = timezone.now()
    if timezone.is_naive(at):
        raise ValueError("access_now needs a timezone-aware datetime.")
    return at.astimezone(CAMPUS_TIME_ZONE)


def access_snapshot(
    at: datetime | None = None, building_ids=None, lookahead_days: int = ACCESS_LOOKAHEAD_DAYS
) -> AccessSnapshot:
    """Load calendar periods and access windows for ``building_ids`` (all
    buildings when None) in at most two queries.

    The snapshot covers ``at``'s local date plus ``lookahead_days``, which by
    default is what ``access_now`` needs to find the next change.
    """
    first_date = _localize(at).date()
    last_date = first_date + timedelta(days=lookahead_days)
    wanted = None if building_ids is None else frozenset(building_ids)
    if wanted is not None and not wanted:
        # No buildings to answer for, so nothing needs loading.
        return AccessSnapshot(first_date, last_date, (), {}, wanted)

    periods = tuple(
        CalendarPeriod.objects.filter(end_date__gte=first_date, start_date__lte=last_date)
    )
    windows: dict = {}
    rows = BuildingAccessWindow.objects.all()
    if wanted is not None:
        rows = rows.filter(building_id__in=wanted)
    for row in rows.order_by("start_time"):
        by_schedule = windows.setdefault(row.building_id, {})
        by_day = by_schedule.setdefault(row.schedule_type, {})
        by_day.setdefault(row.day_type, []).append(
            AccessSpan(row.start_time, row.end_time, row.access_level, row.note)
        )
    return AccessSnapshot(first_date, last_date, periods, windows, wanted)


def _plan_for_date(building, day: date, snapshot: AccessSnapshot) -> _DayPlan:
    covering = [p for p in snapshot.periods if p.start_date <= day <= p.end_date]

    holidays = sorted(
        (p for p in covering if p.kind == CalendarPeriod.Kind.HOLIDAY),
        key=lambda p: (p.start_date, p.name),
    )
    if holidays:
        # Master rule (D12): every building is restricted on a holiday.
        return _DayPlan("restricted", "holiday", False, holidays[0].name, [], None, None)

    breaks = [p for p in covering if p.kind == CalendarPeriod.Kind.BREAK]
    if not APPLY_UNCONFIRMED_PERIODS:
        breaks = [p for p in breaks if not p.unconfirmed]
    chosen_break = min(breaks, key=lambda p: (p.unconfirmed, p.start_date, p.name), default=None)

    by_schedule = snapshot.windows.get(building.pk, {})
    term_windows = by_schedule.get(BuildingAccessWindow.ScheduleType.TERM)
    break_windows = by_schedule.get(BuildingAccessWindow.ScheduleType.BREAK)

    if chosen_break is not None and break_windows:
        return _windows_plan(break_windows, day, "break", chosen_break.unconfirmed, chosen_break)
    if term_windows:
        # Also the safe fallback for a break with no break windows (D5).
        return _windows_plan(term_windows, day, "term", False, None)
    # No window of the type needed: never invent "restricted" from windows of
    # the other schedule type; use the building's typical hours instead.
    return _typical_plan(building)


def _windows_plan(by_day: dict, day: date, basis: str, unconfirmed: bool, period) -> _DayPlan:
    """Spans for ``day``: a specific-day row set outranks weekday / weekend."""
    weekday = day.weekday()
    group = "weekday" if weekday < 5 else "weekend"
    spans = by_day.get(_DAY_TYPES[weekday]) or by_day.get(group) or []
    name = period.name if period is not None and basis == "break" else ""
    return _DayPlan("windows", basis, unconfirmed, name, spans, None, None)


def _typical_plan(building) -> _DayPlan:
    opens, closes = building.typical_open_time, building.typical_close_time
    if opens is None or closes is None:
        return _DayPlan("unknown", "unknown", False, "", [], None, None)
    if opens == closes:
        spans = [AccessSpan(time.min, _END_OF_DAY, OPEN, "")]
    elif opens < closes:
        spans = [AccessSpan(opens, closes, OPEN, "")]
    else:
        spans = [AccessSpan(time.min, closes, OPEN, ""), AccessSpan(opens, _END_OF_DAY, OPEN, "")]
    return _DayPlan("typical", "typical_hours", False, "", spans, opens, closes)


def _level_and_note(plan: _DayPlan, moment: time) -> tuple[str | None, str]:
    if plan.mode == "restricted":
        return RESTRICTED, ""
    if plan.mode == "unknown":
        return None, ""
    if plan.mode == "typical":
        inside = inside_typical_hours(plan.opens, plan.closes, moment)
        return (OPEN if inside else RESTRICTED), ""
    for span in plan.spans:
        if span.start <= moment < span.end:
            return span.level, span.note
    return RESTRICTED, ""


def _breakpoints(plan: _DayPlan) -> list[time]:
    """Local times within the day at which the level may change."""
    points = {time.min}
    if plan.mode == "typical":
        points.update((plan.opens, plan.closes))
    else:
        for span in plan.spans:
            points.update((span.start, span.end))
    return sorted(points)


def access_now(building, at: datetime | None = None, *, snapshot=None) -> AccessStatus:
    """Door access for ``building`` at the aware datetime ``at`` (default now).

    ``at`` is converted to America/New_York before anything is compared; a
    naive datetime raises ValueError. Pass a ``snapshot`` from
    ``access_snapshot`` (same local date, covering this building) to rank many
    buildings without a query each; without one this issues two queries.
    """
    local = _localize(at)
    today = local.date()
    if snapshot is None:
        snapshot = access_snapshot(local, [building.pk])
    if (
        snapshot.first_date > today
        or today + timedelta(days=ACCESS_LOOKAHEAD_DAYS) > snapshot.last_date
    ):
        raise ValueError("The access snapshot does not cover this date.")
    if snapshot.building_ids is not None and building.pk not in snapshot.building_ids:
        raise ValueError("The access snapshot was not loaded for this building.")

    plan = _plan_for_date(building, today, snapshot)
    level, note = _level_and_note(plan, local.time())

    next_change_at = next_level = None
    if level is not None:
        for offset in range(ACCESS_LOOKAHEAD_DAYS + 1):
            day = today + timedelta(days=offset)
            day_plan = plan if offset == 0 else _plan_for_date(building, day, snapshot)
            for point in _breakpoints(day_plan):
                moment = datetime.combine(day, point, tzinfo=CAMPUS_TIME_ZONE)
                # Compare in UTC: two aware datetimes sharing one ZoneInfo are
                # compared by wall clock, which is wrong across a DST change.
                if moment.astimezone(UTC) <= local.astimezone(UTC):
                    continue
                point_level, _ = _level_and_note(day_plan, point)
                if point_level != level:
                    next_change_at, next_level = moment, point_level
                    break
            if next_change_at is not None:
                break

    changes_soon = next_change_at is not None and next_change_at.astimezone(UTC) - local.astimezone(
        UTC
    ) <= timedelta(minutes=ACCESS_CHANGE_SOON_MINUTES)
    return AccessStatus(
        level=level,
        changes_soon=changes_soon,
        next_change_at=next_change_at,
        next_level=next_level,
        basis=plan.basis,
        unconfirmed=plan.unconfirmed,
        period_name=plan.period_name,
        note=note,
        today_windows=list(plan.spans),
    )


def _open_spans_on(plan: _DayPlan, day: date) -> list[tuple[datetime, datetime]]:
    """The open or ID-required intervals of ``plan`` that start on ``day``, as aware datetimes.

    A typical-hours close before the open runs past midnight and belongs to the opening day. A
    door-access span that ends at 23:59:59 stands for midnight, so that it can join the next
    day's span (see ``open_intervals``).
    """

    def at(moment: date, clock: time) -> datetime:
        return datetime.combine(moment, clock, tzinfo=CAMPUS_TIME_ZONE)

    next_day = day + timedelta(days=1)
    if plan.mode == "typical":
        if plan.opens == plan.closes:
            return [(at(day, time.min), at(next_day, time.min))]
        closing_day = day if plan.opens < plan.closes else next_day
        return [(at(day, plan.opens), at(closing_day, plan.closes))]
    if plan.mode != "windows":
        return []
    return [
        (
            at(day, span.start),
            at(next_day, time.min) if span.end == _END_OF_DAY else at(day, span.end),
        )
        for span in plan.spans
        if span.level in (OPEN, ID_REQUIRED)
    ]


def open_intervals(
    building, day: date, snapshot: AccessSnapshot
) -> list[tuple[datetime, datetime]] | None:
    """When ``building`` is open on the local date ``day``, as aware (start, end) pairs, ends
    exclusive; ``None`` when its hours are unknown, ``[]`` when it is closed all day.

    "Open" is door access of either kind, open to all or 49er ID required. Hours past midnight
    belong to the day they started on: a facility open Monday 7 AM to Tuesday 2 AM has one Monday
    interval, and Tuesday's own interval starts at Tuesday's open time. ``snapshot`` must cover
    the day before and the day after ``day``, because a span that ends at midnight continues into
    the next day's span that starts at midnight.
    """
    plan = _plan_for_date(building, day, snapshot)
    if plan.mode == "unknown":
        return None
    intervals = _open_spans_on(plan, day)
    if plan.mode == "windows":
        # Door-access windows cannot cross midnight, so an overnight stretch is two rows. Join the
        # one that starts at midnight to the span before it, on the day the stretch began.
        midnight = datetime.combine(day, time.min, tzinfo=CAMPUS_TIME_ZONE)
        before = _plan_for_date(building, day - timedelta(days=1), snapshot)
        if before.mode == "windows" and any(
            end == midnight for _, end in _open_spans_on(before, day - timedelta(days=1))
        ):
            intervals = [(start, end) for start, end in intervals if start != midnight]
        after = _plan_for_date(building, day + timedelta(days=1), snapshot)
        if after.mode == "windows":
            following = {
                start: end for start, end in _open_spans_on(after, day + timedelta(days=1))
            }
            intervals = [(start, following.get(end, end)) for start, end in intervals]
    intervals.sort()
    merged: list[tuple[datetime, datetime]] = []
    for start, end in intervals:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def access_status_payload(status: AccessStatus) -> dict:
    """``status`` as JSON-serialisable data: times as ISO 8601 / "HH:MM"."""
    return {
        "level": status.level,
        "changes_soon": status.changes_soon,
        "next_change_at": status.next_change_at.isoformat() if status.next_change_at else None,
        "next_level": status.next_level,
        "basis": status.basis,
        "unconfirmed": status.unconfirmed,
        "period_name": status.period_name,
        "note": status.note,
        "today_windows": [
            {
                "start": span.start.strftime("%H:%M"),
                "end": span.end.strftime("%H:%M"),
                "level": span.level,
                "note": span.note,
            }
            for span in status.today_windows
        ],
    }

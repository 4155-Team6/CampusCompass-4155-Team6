"""The My reports page's cards: what each of a student's reports looks like now. Read-only."""

import math
from datetime import timedelta

from django.db.models import Count
from django.db.models.functions import Coalesce
from django.utils import timezone

from .contacts import contacts_for_reports
from .models import Report
from .report_actions import can_reopen, mine
from .reports import reopen_deadline

Status = Report.Status
FILTERS = {
    "all": ("All", Status.values),
    "active": ("Active", [Status.OPEN, Status.IN_PROGRESS]),
    "closed": ("Closed", [Status.RESOLVED, Status.DISMISSED]),
}
_STEPS = (Status.OPEN, Status.IN_PROGRESS, Status.RESOLVED)


def clean_filter(value):
    return value if value in FILTERS else "all"


def day_label(when, now):
    """The weekday for the last week, otherwise the date: "Tuesday" could be any Tuesday."""
    local, today = timezone.localtime(when), timezone.localtime(now).date()
    if today - local.date() < timedelta(days=7):
        return f"{local:%A}"
    year = "" if local.year == today.year else f", {local.year}"
    return f"{local:%b} {local.day}{year}"


def _card(report, user, place, now):
    others = report.students - 1
    if others > 0:
        who = f"you and {others} other{'' if others == 1 else 's'}"
    else:
        who = "reported by you"
    when = ""
    if report.status == Status.RESOLVED and report.fixed_at:
        when = f"Fixed {day_label(report.fixed_at, now)}"
    elif report.status == Status.IN_PROGRESS and report.status_changed_at:
        when = f"In progress since {day_label(report.status_changed_at, now)}"
    days_left = 0
    if can_reopen(report, now):
        left = reopen_deadline(report.fixed_at) - now
        days_left = max(1, math.ceil(left / timedelta(days=1)))
    reached = _STEPS.index(report.status) if report.status in _STEPS else None
    return {
        "id": report.pk,
        "title": report.title,
        "place": place,
        "who": who,
        "status": report.status,
        "status_label": report.student_status,
        "note": report.status_note,
        "noted_on": (day_label(report.status_changed_at, now) if report.status_changed_at else ""),
        "when": when,
        "days_left": days_left,
        "report_again": report.status == Status.RESOLVED and not days_left,
        # The Reported, In progress, Fixed track. A closed report never got along it.
        "steps": (
            [
                {"label": Report.STUDENT_STATUS_LABELS[step], "done": index <= reached}
                for index, step in enumerate(_STEPS)
            ]
            if reached is not None
            else []
        ),
        "changed": report.status_changed_at.isoformat() if report.status_changed_at else "",
    }


def cards(user, *, show="all", changed_since=None, now=None):
    """``user``'s cards, the most recently changed first. ``changed_since`` keeps only reports
    whose status changed after it."""
    now = now or timezone.now()
    reports = (
        mine(user)
        .filter(status__in=FILTERS[clean_filter(show)][1])
        .annotate(students=Count("voices"))
        .order_by(Coalesce("status_changed_at", "created_at").desc(), "-pk")
    )
    if changed_since is not None:
        reports = reports.filter(status_changed_at__gt=changed_since)
    reports = list(reports)
    contacts = contacts_for_reports(reports)

    def place(report):
        contact = contacts[(report.target_type, report.target_id)]
        return contact.target_label if contact else "A removed place"

    return [_card(report, user, place(report), now) for report in reports]

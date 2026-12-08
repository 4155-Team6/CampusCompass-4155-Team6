"""Report helpers. The admin queue flags age; it never auto-closes a row."""

from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .contacts import contact_for_target
from .models import Report

# Phase 10 Task 6. Open (and in-progress) reports this old show a stale flag
# in admin. Resolved and dismissed reports are not flagged, and nothing is
# deleted or status-flipped by this check.
REPORT_STALE_DAYS = 7

_STILL_OPEN = ("open", "in_progress")


def is_stale(report, now=None) -> bool:
    """True when ``report`` is still open and ``created_at`` is at least
    ``REPORT_STALE_DAYS`` ago. Unsaved rows are never stale.
    """
    if report.status not in _STILL_OPEN or report.created_at is None:
        return False
    now = now or timezone.now()
    return report.created_at <= now - timedelta(days=REPORT_STALE_DAYS)


Status = Report.Status

# From each status, where it may go. Resolved to open is a reopen; dismissed is final.
TRANSITIONS = {
    Status.OPEN: (Status.IN_PROGRESS, Status.RESOLVED, Status.DISMISSED),
    Status.IN_PROGRESS: (Status.OPEN, Status.RESOLVED, Status.DISMISSED),
    Status.RESOLVED: (Status.OPEN,),
    Status.DISMISSED: (),
}

NOT_ALLOWED = "A report that is {current} cannot be changed to {new}."
STAFF_ONLY = "Only staff can change a report's status."
REOPEN_TOO_LATE = (
    "This was fixed more than {days} days ago, so it can't be reopened. Send a new report."
)
NOTE_TOO_LONG = "Keep the status note to {max} characters or fewer."


def default_title(target_type: str, target_id: int, issue_type: str = "") -> str:
    """A title for a report that came without one: the issue type and the place name."""
    contact = contact_for_target(target_type, target_id)
    place = contact.target_label if contact else "a removed place"
    kind = Report.IssueType(issue_type).label if issue_type else "Problem"
    return f"{kind}: {place}"[: Report.TITLE_MAX]


def check_transition(current: str, new: str, *, actor, fixed_at, now) -> None:
    """Raise ``ValidationError`` unless ``actor`` may move a report from ``current`` to ``new``.

    Staff may make any move in ``TRANSITIONS``. A student may only reopen, and only up to
    ``REPORT_REOPEN_DAYS`` after ``fixed_at``; a report with no ``fixed_at`` has no known fix
    time, so only staff can reopen it.
    """
    if new not in TRANSITIONS[current]:
        raise ValidationError(
            NOT_ALLOWED.format(current=Status(current).label.lower(), new=Status(new).label.lower())
        )
    if actor.is_staff:
        return
    if current != Status.RESOLVED:
        raise ValidationError(STAFF_ONLY)
    days = settings.REPORT_REOPEN_DAYS
    if fixed_at is None or now - fixed_at > timedelta(days=days):
        raise ValidationError(REOPEN_TOO_LATE.format(days=days))


def change_status(report: Report, new: str, *, actor, note: str = "", now=None) -> Report:
    """Move ``report`` to ``new``: the one place a report's status changes.

    ``note`` replaces ``status_note``, so a note about an earlier status never lingers.
    ``resolved_by`` is the actor while the report is resolved and empty otherwise. Updates and
    returns ``report``. Raises ``ValidationError`` with a message fit to show the person.
    """
    note = (note or "").strip()
    note_max = Report._meta.get_field("status_note").max_length
    if len(note) > note_max:
        raise ValidationError(NOTE_TOO_LONG.format(max=note_max))
    now = now or timezone.now()
    with transaction.atomic():
        # The stored row decides, not the caller's copy, which may be out of date.
        current = Report.objects.select_for_update().get(pk=report.pk)
        check_transition(current.status, new, actor=actor, fixed_at=current.fixed_at, now=now)
        reopening = current.status == Status.RESOLVED
        report.status = new
        report.status_note = note
        report.status_changed_at = now
        report.fixed_at = now if new == Status.RESOLVED else None
        report.resolved_by = actor if new == Status.RESOLVED else None
        report.reopened_count = current.reopened_count + (1 if reopening else 0)
        report.save(
            update_fields=[
                "status",
                "status_note",
                "status_changed_at",
                "fixed_at",
                "resolved_by",
                "reopened_count",
            ]
        )
    return report

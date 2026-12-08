"""Report helpers. The admin queue flags age; it never auto-closes a row."""

from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from .contacts import contact_for_target
from .models import Report
from .notifications import notify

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
DISMISS_NEEDS_NOTE = "Add a note saying why, so students can see why it was closed."

NOTIFICATION_TYPE = "report"


def default_title(target_type: str, target_id: int, issue_type: str = "") -> str:
    """A title for a report that came without one: the issue type and the place name."""
    contact = contact_for_target(target_type, target_id)
    place = contact.target_label if contact else "a removed place"
    kind = Report.IssueType(issue_type).label if issue_type else "Problem"
    return f"{kind}: {place}"[: Report.TITLE_MAX]


def reopen_deadline(fixed_at):
    """The last moment a student may reopen a report fixed at ``fixed_at`` (None if unknown)."""
    return fixed_at + timedelta(days=settings.REPORT_REOPEN_DAYS) if fixed_at else None


def check_transition(current: str, new: str, *, actor, fixed_at, now, note: str = "") -> None:
    """Raise ``ValidationError`` unless ``actor`` may move a report from ``current`` to ``new``.

    Staff may make any move in ``TRANSITIONS``. A student may only reopen, and only up to
    ``REPORT_REOPEN_DAYS`` after ``fixed_at``; a report with no ``fixed_at`` has no known fix
    time, so only staff can reopen it. ``note`` is required to dismiss and limited in length.
    """
    if new not in TRANSITIONS[current]:
        raise ValidationError(
            NOT_ALLOWED.format(current=Status(current).label.lower(), new=Status(new).label.lower())
        )
    if not actor.is_staff:
        if current != Status.RESOLVED:
            raise ValidationError(STAFF_ONLY)
        deadline = reopen_deadline(fixed_at)
        if deadline is None or now > deadline:
            raise ValidationError(REOPEN_TOO_LATE.format(days=settings.REPORT_REOPEN_DAYS))
    note_max = Report._meta.get_field("status_note").max_length
    if len(note) > note_max:
        raise ValidationError(NOTE_TOO_LONG.format(max=note_max))
    if new == Status.DISMISSED and not note:
        raise ValidationError(DISMISS_NEEDS_NOTE)


def participants(report: Report):
    """Everyone behind a report: its author and the voice holders, each once."""
    ids = set(report.voices.values_list("user_id", flat=True))
    if report.user_id:
        ids.add(report.user_id)
    return get_user_model().objects.filter(pk__in=ids).order_by("pk")


def _announce(report: Report) -> None:
    """Tell everyone behind a place report its new status. Never says who changed it. Reports about
    club announcements are moderation matters and send nothing."""
    if report.target_type not in Report.PLACE_TYPES:
        return
    message = f'Your report "{report.title}" is now {report.student_status}.'
    if report.status_note:
        message += f" Note: {report.status_note}"
    for user in participants(report):
        notify(user=user, type=NOTIFICATION_TYPE, message=message, link_url=reverse("my_reports"))


def change_status(
    report: Report, new: str, *, actor, note: str = "", now=None, announce=None
) -> Report:
    """Move ``report`` to ``new``: the one place a report's status changes.

    ``note`` replaces ``status_note``, so a note about an earlier status never lingers.
    ``resolved_by`` is the actor while the report is resolved and empty otherwise. The students
    behind the report are notified when ``announce`` is true (by default, when staff make the
    change). Updates and returns ``report``. Raises ``ValidationError`` with a message fit to show the person.
    """
    note = (note or "").strip()
    announce = actor.is_staff if announce is None else announce
    now = now or timezone.now()
    with transaction.atomic():
        # The stored row decides, not the caller's copy, which may be out of date.
        current = Report.objects.select_for_update().get(pk=report.pk)
        check_transition(
            current.status, new, actor=actor, fixed_at=current.fixed_at, now=now, note=note
        )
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
        if announce:
            # The title is the stored one: the caller's copy may hold unsaved edits.
            report.title = current.title
            _announce(report)
    return report

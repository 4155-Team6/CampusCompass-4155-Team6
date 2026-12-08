"""What a student can do with reports: file one, add their voice, reopen a fix or report it
again."""

from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .models import Report, ReportVoice
from .rate_limit import assert_can_submit
from .report_issues import ACTIVE
from .reports import change_status, reopen_deadline
from .request_ids import positive_int

HOURLY_LIMIT = (
    "You've sent {limit} reports in the last hour, which is the most allowed. "
    "Try again in about {minutes} minute{s}."
)
NO_LONGER_OPEN = "That problem is no longer open. If you still see it, send a new report."


def create_report(user, **fields):
    """File a report for ``user``, refusing one beyond ``REPORT_MAX_PER_HOUR`` in the last hour.

    Raises ``ValidationError`` (this limit, or the weekly submission cap in ``Report.save``).
    Reports about club announcements do not count toward the hourly limit.
    """
    now = timezone.now()
    with transaction.atomic():
        # Lock the user's row so two requests at once cannot both take the last slot.
        get_user_model().objects.select_for_update().get(pk=user.pk)
        # The weekly cap first: when both apply it is the longer wait, so it is the one to show.
        assert_can_submit(user)
        recent = sorted(
            Report.objects.filter(
                user=user,
                target_type__in=Report.PLACE_TYPES,
                created_at__gt=now - timedelta(hours=1),
            ).values_list("created_at", flat=True)
        )
        limit = settings.REPORT_MAX_PER_HOUR
        if len(recent) >= limit:
            wait = recent[0] + timedelta(hours=1) - now if recent else timedelta(hours=1)
            minutes = max(1, -int(-wait.total_seconds() // 60))
            raise ValidationError(
                HOURLY_LIMIT.format(limit=limit, minutes=minutes, s="" if minutes == 1 else "s")
            )
        return Report.objects.create(user=user, **fields)


def mine(user):
    """The place reports ``user`` filed or added their voice to, as far as they may see them."""
    return (
        Report.objects.shown_to(user)
        .filter(Q(user=user) | Q(pk__in=user.report_voices.values("report_id")))
        .filter(target_type__in=Report.PLACE_TYPES)
    )


def reopen(user, report):
    """Reopen a fixed report for one of the students behind it. True if this call reopened it,
    False if it was already open again. Raises ``ValidationError`` when it is closed or the
    window has passed. Nobody is notified."""
    with transaction.atomic():
        current = Report.objects.select_for_update().get(pk=report.pk)
        if current.status in ACTIVE:
            return False
        change_status(current, Report.Status.OPEN, actor=user, announce=False)
    return True


def can_reopen(report, now) -> bool:
    deadline = reopen_deadline(report.fixed_at)
    return report.status == Report.Status.RESOLVED and deadline is not None and now <= deadline


def followup_source(user, raw_id):
    """The report ``raw_id`` names, if ``user`` may file it again: one of theirs, fixed, and too
    long ago to reopen. None otherwise."""
    pk = positive_int(raw_id)
    report = mine(user).filter(pk=pk, status=Report.Status.RESOLVED).first() if pk else None
    if report is None or can_reopen(report, timezone.now()):
        return None
    return report


def add_voice(user, report):
    """Add ``user``'s voice to an open or in-progress report. True if it is new, False if they
    already had one. Raises ``ValidationError`` when the report is fixed or closed."""
    if report.status not in ACTIVE:
        raise ValidationError(NO_LONGER_OPEN)
    _voice, created = ReportVoice.objects.get_or_create(report=report, user=user)
    return created

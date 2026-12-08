"""What a student can do with reports: file a new one, or add their voice to one."""

from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import Report, ReportVoice
from .rate_limit import assert_can_submit
from .report_issues import ACTIVE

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


def add_voice(user, report):
    """Add ``user``'s voice to an open or in-progress report. True if it is new, False if they
    already had one. Raises ``ValidationError`` when the report is fixed or closed."""
    if report.status not in ACTIVE:
        raise ValidationError(NO_LONGER_OPEN)
    _voice, created = ReportVoice.objects.get_or_create(report=report, user=user)
    return created

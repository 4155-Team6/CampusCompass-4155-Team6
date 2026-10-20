"""Report helpers. The admin queue flags age; it never auto-closes a row."""

from datetime import timedelta

from django.utils import timezone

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

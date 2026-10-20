"""Combined submission rate limit for student contributions.

Phase 5 Task 7: a cap of 25 submissions per user per rolling 7-day window,
counted from existing rows rather than a stored counter. Sources are a
registered list so a new submission type can join without rewriting the
quota logic.

Call ``assert_can_submit(user)`` before inserting a new submission. Report,
Club, Tip and ClubAnnouncement creation do this automatically in ``save``.
"""

from datetime import timedelta

from django.core.exceptions import ValidationError
from django.utils import timezone

SUBMISSION_CAP = 25
SUBMISSION_WINDOW = timedelta(days=7)


class SubmissionLimitExceeded(ValidationError):
    """Raised when a user already has SUBMISSION_CAP rows in the window."""

    def __init__(self, retry_at):
        self.retry_at = retry_at
        when = timezone.localtime(retry_at).strftime("%B %d, %Y at %I:%M %p %Z")
        message = (
            f"Submission limit of {SUBMISSION_CAP} per 7 days reached. "
            f"You can submit again on {when}."
        )
        super().__init__(message)


def report_submission_times(user, since):
    """Timestamps of this user's reports in the window. Tips/clubs add siblings."""
    from resources.models import Report

    if user is None:
        return []
    return list(
        Report.objects.filter(user=user, created_at__gte=since).values_list("created_at", flat=True)
    )


def club_registration_times(user, since):
    """Timestamps of this user's club registrations in the window."""
    from resources.models import Club

    if user is None:
        return []
    return list(
        Club.objects.filter(submitted_by=user, created_at__gte=since).values_list(
            "created_at", flat=True
        )
    )


def tip_submission_times(user, since):
    """Timestamps of this user's tips in the window."""
    from resources.models import Tip

    if user is None:
        return []
    return list(
        Tip.objects.filter(user=user, created_at__gte=since).values_list("created_at", flat=True)
    )


def announcement_submission_times(user, since):
    """Timestamps of this user's club announcements in the window."""
    from resources.models import ClubAnnouncement

    if user is None:
        return []
    return list(
        ClubAnnouncement.objects.filter(author=user, created_at__gte=since).values_list(
            "created_at", flat=True
        )
    )


# Each callable is (user, since) -> iterable of timezone-aware datetimes.
SUBMISSION_SOURCES = [
    report_submission_times,
    club_registration_times,
    tip_submission_times,
    announcement_submission_times,
]


def collect_submission_times(user, now=None):
    now = now or timezone.now()
    since = now - SUBMISSION_WINDOW
    times = []
    for source in SUBMISSION_SOURCES:
        times.extend(source(user, since))
    return times


def assert_can_submit(user, now=None):
    """Raise SubmissionLimitExceeded if this user is at the cap."""
    if user is None:
        return
    now = now or timezone.now()
    times = collect_submission_times(user, now=now)
    if len(times) < SUBMISSION_CAP:
        return
    raise SubmissionLimitExceeded(min(times) + SUBMISSION_WINDOW)

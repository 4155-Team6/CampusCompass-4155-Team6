"""Roll the demo's dates and keep its availability tips live once a day, on the first request
(Phase 20i).

Render's free tier has no cron job, so the first request of each day does it. It runs only when
``settings.DEMO_AUTO_ROLL`` is on (by default only when ``DEMO_MODE`` is). Each worker process checks
once per day; a PostgreSQL advisory lock stops two workers rolling at the same moment, and
``roll_dates`` and ``refresh_tips`` are idempotent, so a second run is harmless anyway.
"""

import logging

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone

from .demo_dates import roll_dates
from .demo_tips import refresh_tips

logger = logging.getLogger(__name__)

# Any fixed number: the lock key shared by every worker.
ADVISORY_LOCK_KEY = 20_251_022


def run_daily_roll():
    """Roll the dates and re-base the seed's availability tips under a transaction-scoped advisory
    lock; returns everything moved, or None when another worker holds the lock. The lock is
    released when the transaction ends."""
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_try_advisory_xact_lock(%s)", [ADVISORY_LOCK_KEY])
            if not cursor.fetchone()[0]:
                return None
        return roll_dates() + refresh_tips()


class DemoDateRollMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.checked_on = None  # the day this process last looked

    def __call__(self, request):
        if settings.DEMO_AUTO_ROLL:
            today = timezone.localdate()
            if self.checked_on != today:
                # Marked first: a failure is logged below and retried tomorrow (or by hand with
                # manage.py roll_demo_dates), not on every request.
                self.checked_on = today
                try:
                    moves = run_daily_roll()
                    if moves:
                        logger.info("Rolled %d demo event(s), showtime(s) and tip(s).", len(moves))
                except Exception:
                    # A date roll must never take the page down; the traceback is in the log.
                    logger.exception("The daily demo date roll failed.")
        return self.get_response(request)

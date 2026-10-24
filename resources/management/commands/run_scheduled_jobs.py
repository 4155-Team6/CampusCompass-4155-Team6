"""
Run every job that has to repeat on a schedule, in one go (one Render cron service runs this).

In order: ``step_parking_occupancy`` (simulated parking numbers), ``send_session_reminders``
(study session reminders) and ``complete_past_events`` (ended registrations become completed).
Each job runs on its own: one that fails is reported and does not stop the ones after it. The
command then exits non-zero and names what failed, so Render marks the run failed and shows it,
instead of a broken job passing quietly.

Usage:
    python manage.py run_scheduled_jobs
"""

import traceback

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

JOBS = ("step_parking_occupancy", "send_session_reminders", "complete_past_events")


class Command(BaseCommand):
    help = "Run the parking step, session reminders and event completion; fail if any job fails."

    def handle(self, *args, **options):
        failed = []
        for job in JOBS:
            self.stdout.write(f"[{job}] start")
            try:
                call_command(job, stdout=self.stdout, stderr=self.stderr)
            except Exception:
                # Reported in full here and again as the exit status below; caught only so the
                # jobs after this one still get their turn.
                failed.append(job)
                self.stderr.write(self.style.ERROR(f"[{job}] FAILED\n{traceback.format_exc()}"))
            else:
                self.stdout.write(f"[{job}] done")
        if failed:
            raise CommandError(f"{len(failed)} of {len(JOBS)} scheduled job(s) failed: {failed}")
        self.stdout.write(self.style.SUCCESS(f"All {len(JOBS)} scheduled jobs ran."))

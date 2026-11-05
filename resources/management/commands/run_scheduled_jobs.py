"""
Run every job that has to repeat on a schedule, in one go (one Render cron service runs this).

In order: ``step_parking_occupancy`` (simulated parking numbers), ``send_session_reminders``
(study session reminders), ``send_room_reminders`` (study room bookings starting soon, in-app only)
and ``complete_past_events`` (ended registrations become completed).
Each job runs on its own: one that fails is reported and does not stop the ones after it. The
command then exits non-zero and names what failed, so Render marks the run failed and shows it,
instead of a broken job passing quietly.

A cron service has its own environment variables, separate from the web service's. So each run first
prints which email provider is active and checks that mail can really be sent from here (a key for
brevo or resend, and a public SITE_URL for the links). If not, the reminders are skipped, the other jobs
still run, and the run fails with a message saying what to set; otherwise the reminders would be
logged to the console and nobody would get them.

Usage:
    python manage.py run_scheduled_jobs
"""

import traceback

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

JOBS = (
    "step_parking_occupancy",
    "send_session_reminders",
    "send_room_reminders",
    "complete_past_events",
)
EMAIL_JOBS = ("send_session_reminders",)
KEY_SETTINGS = {"brevo": "BREVO_API_KEY", "resend": "RESEND_API_KEY"}
LOCAL_SITE_URL = "http://localhost:8000"


def email_problem() -> str:
    """Why mail cannot really be sent from this process, or "" when it can (or is deliberately the
    console provider, which sends nothing and needs nothing)."""
    provider = settings.EMAIL_PROVIDER
    key_name = KEY_SETTINGS.get(provider)
    if key_name is None:
        return ""
    if not getattr(settings, key_name):
        return (
            f"EMAIL_PROVIDER is {provider} but {key_name} is empty. Set {key_name} in this cron "
            "service's own Environment tab in Render; it does not share the web service's."
        )
    if settings.SITE_URL.rstrip("/") == LOCAL_SITE_URL:
        return (
            f"EMAIL_PROVIDER is {provider} but SITE_URL is not set, so links in emails would point at "
            f"{LOCAL_SITE_URL}. Set SITE_URL in this cron service's own Environment tab."
        )
    return ""


class Command(BaseCommand):
    help = "Run the parking step, session reminders and event completion; fail if any job fails."

    def handle(self, *args, **options):
        failed = []
        self.stdout.write(
            f"Email provider: {settings.EMAIL_PROVIDER}; links to {settings.SITE_URL}; "
            f"confirmed address required: {settings.EMAIL_VERIFICATION_REQUIRED}"
        )
        problem = email_problem()
        if problem:
            self.stderr.write(self.style.ERROR(f"Email is not set up: {problem}"))
        for job in JOBS:
            if problem and job in EMAIL_JOBS:
                failed.append(job)
                self.stderr.write(self.style.ERROR(f"[{job}] SKIPPED: email is not set up"))
                continue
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
            detail = f" Email is not set up: {problem}" if problem else ""
            raise CommandError(
                f"{len(failed)} of {len(JOBS)} scheduled job(s) failed: {failed}.{detail}"
            )
        self.stdout.write(self.style.SUCCESS(f"All {len(JOBS)} scheduled jobs ran."))

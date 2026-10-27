"""
Notify every student whose club-less study session starts within
SESSION_REMINDER_LEAD_MINUTES (Phase 14 Task 9, Group A).

This project has no cron/scheduler configured (same gap
resources/management/commands/complete_past_events.py already accepted —
see its own docstring), so this command is meant to be run periodically by
a real deploy's scheduler. Unlike complete_past_events, nothing calls this
opportunistically from a view: a reminder is time-sensitive in a way "my
events" status correctness isn't, so running it only when a page happens to
load wouldn't actually deliver a useful reminder.

Usage:
    python manage.py send_session_reminders
"""

from django.core.management.base import BaseCommand

from resources.event_emails import send_reminder_emails
from resources.events import send_session_reminders


class Command(BaseCommand):
    help = "Notify registrants of club-less study sessions starting soon."

    def handle(self, *args, **options):
        count = send_session_reminders()
        self.stdout.write(self.style.SUCCESS(f"Sent {count} session reminder(s)."))
        emailed = send_reminder_emails()
        self.stdout.write(self.style.SUCCESS(f"Handled {emailed} reminder email(s)."))

"""
Remind students whose study room booking starts within ROOM_REMINDER_LEAD_MINUTES (Phase 16).

In-app only: there is no room email kind. Run by ``run_scheduled_jobs`` with the other jobs, and
safe to run twice, because each booking is marked as reminded.

Usage:
    python manage.py send_room_reminders
"""

from django.core.management.base import BaseCommand

from resources.rooms import send_room_reminders


class Command(BaseCommand):
    help = "Notify students whose booked study room starts soon."

    def handle(self, *args, **options):
        count = send_room_reminders()
        self.stdout.write(self.style.SUCCESS(f"Sent {count} room reminder(s)."))

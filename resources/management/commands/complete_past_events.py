"""
Flip registered -> completed for every EventRegistration whose event has
ended (Phase 7 Task 8).

This project has no cron/scheduler configured (checked: no existing
periodic-task pattern anywhere), so this command is meant to be run
periodically by a real deploy's scheduler. The "my events" view also calls
resources.events.complete_past_events() itself before rendering, so a
student's status always reads correctly even without this command running —
this command exists for anywhere else that needs the data to be correct at
rest (the admin, a report, another day's seed run).

Usage:
    python manage.py complete_past_events
"""

from django.core.management.base import BaseCommand

from resources.events import complete_past_events


class Command(BaseCommand):
    help = "Flip past-due registered EventRegistrations to completed."

    def handle(self, *args, **options):
        count = complete_past_events()
        self.stdout.write(self.style.SUCCESS(f"Completed {count} past-due registration(s)."))

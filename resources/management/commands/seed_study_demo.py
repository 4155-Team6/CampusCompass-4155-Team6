"""
Keep the Study groups page populated with demo study sessions. See ``resources/study_demo.py``.

Refuses to run unless the environment variable DEMO_SEED_ENABLED is "true". Safe to run again: it
only creates the shortfall below ``--target``. ``--dry-run`` does the whole run and rolls it back,
so what it prints is what a real run would do (slots are picked at random, so times differ).

Usage:
    python manage.py seed_study_demo [--target 10] [--cleanup-days 90] [--dry-run]
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from resources.study_demo import DemoAccountConflict, seed


def _whole_number(value):
    number = int(value)
    if number < 0:
        raise ValueError
    return number


class Command(BaseCommand):
    help = "Top up the demo study sessions and delete old ones."

    def add_arguments(self, parser):
        parser.add_argument(
            "--target", type=_whole_number, default=10, help="Upcoming demo sessions to keep."
        )
        parser.add_argument(
            "--cleanup-days",
            type=_whole_number,
            default=90,
            help="Delete demo sessions that ended more than this many days ago.",
        )
        parser.add_argument(
            "--dry-run", action="store_true", help="Print what would happen and change nothing."
        )

    def handle(self, *args, **options):
        if not settings.DEMO_SEED_ENABLED:
            raise CommandError('Set DEMO_SEED_ENABLED to "true" to run the demo study seed.')
        dry = options["dry_run"]
        try:
            with transaction.atomic():
                result = seed(target=options["target"], cleanup_days=options["cleanup_days"])
                lines = [self._describe(event) for event in result["created"]]
                filled = [f"  full with a waitlist: {event.title}" for event in result["full"]]
                if dry:
                    transaction.set_rollback(True)
        except DemoAccountConflict as error:
            raise CommandError(str(error)) from error

        if dry:
            self.stdout.write("Dry run: nothing was saved.")
        for line in lines + filled:
            self.stdout.write(line)
        verb = "Would create" if dry else "Created"
        removed = "would delete" if dry else "deleted"
        self.stdout.write(
            self.style.SUCCESS(
                f"{verb} {len(lines)} demo session(s); {removed} {result['deleted']} old one(s)."
            )
        )
        if result["skipped"]:
            self.stdout.write(
                self.style.WARNING(f"Skipped {result['skipped']}: no free slot was found.")
            )

    def _describe(self, event):
        start = timezone.localtime(event.start_time)
        minutes = int((event.end_time - event.start_time).total_seconds() // 60)
        place = ", ".join(
            part
            for part in (event.building.name if event.building else "", event.location_detail)
            if part
        )
        return (
            f"  {start:%a %Y-%m-%d %H:%M} {minutes:>3} min  {event.get_meeting_mode_display():<9} "
            f"{event.course_tag}: {event.title} ({event.capacity} seats) {place or 'Online'}"
        )

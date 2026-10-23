"""
Move the demo's past events and showtimes forward in whole weeks (Phase 20i).

``seed_demo`` re-anchors the demo to the day it runs; nothing does between deploys. This moves only
the seed's own events and the theater's seeded showtimes (never a student's event) that started more
than a day ago, by whole weeks so the weekday and time of day stay the same, to the last week of the
six-week horizon. Registrations and notifications are untouched. Safe to run again: it prints what it
moved, and a second run moves nothing. See ``resources/demo_dates.py`` for the rules.

Usage:
    python manage.py roll_demo_dates [--dry-run]
"""

from django.core.management.base import BaseCommand

from resources.demo_dates import roll_dates


class Command(BaseCommand):
    help = "Roll the seed's past events and showtimes forward by whole weeks."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run", action="store_true", help="Print what would move and change nothing."
        )

    def handle(self, *args, **options):
        dry = options["dry_run"]
        moves = roll_dates(dry_run=dry)
        verb = "would move" if dry else "moved"
        for move in moves:
            self.stdout.write(
                f"  [{move.kind}] {move.label}: {move.old:%a %Y-%m-%d %H:%M} -> "
                f"{move.new:%a %Y-%m-%d %H:%M} (+{move.weeks} week{'s' if move.weeks != 1 else ''})"
            )
        events = sum(1 for m in moves if m.kind == "event")
        shows = len(moves) - events
        if moves:
            self.stdout.write(
                self.style.SUCCESS(
                    f"{verb.capitalize()} {events} event(s) and {shows} showtime(s)."
                )
            )
        else:
            self.stdout.write("Nothing to roll: no seed event or showtime is more than a day old.")

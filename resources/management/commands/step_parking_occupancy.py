"""
Step every tracked ParkingFacility's occupied_spaces one tick toward a
simulated time-of-day target (Phase 8 Task 1, Group A).

No real-time parking feed exists for UNC Charlotte — this is simulated data
by design (see resources/parking.py's module docstring), and every place it's
displayed must label it as such. Meant to run on a schedule in production (render.yaml's campus-compass-scheduled-jobs cron job
runs it every 10 minutes through ``run_scheduled_jobs``); nothing here needs to run locally except
to see the numbers move.

Usage:
    python manage.py step_parking_occupancy
"""

from django.core.management.base import BaseCommand

from resources.parking import step_all_facilities


class Command(BaseCommand):
    help = "Step simulated occupancy for every tracked ParkingFacility one tick."

    def handle(self, *args, **options):
        count = step_all_facilities()
        self.stdout.write(self.style.SUCCESS(f"Stepped occupancy for {count} facility(ies)."))

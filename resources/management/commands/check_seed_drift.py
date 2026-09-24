"""
Check whether the live database matches resources/seed_demo_data.py.

get_or_create only applies `defaults` on first creation — if a row already
exists, editing the source file has no effect on it until it's deleted and
recreated. This command surfaces exactly that kind of drift: rows whose
current database values disagree with what the file currently says, so
mismatches can be found and fixed in one pass instead of one shell query
at a time.

This is read-only. It changes nothing — it only reports.

Usage:
    python manage.py check_seed_drift
"""

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from resources.models import Building, Category, ParkingFacility, Resource
from resources.seed_demo_data import (
    BUILDINGS,
    CATEGORIES,
    PARKING_FACILITIES,
    RESOURCES,
    TEST_USERS,
)

User = get_user_model()

# ~1 meter. Python and Postgres round the same underlying binary float
# slightly differently depending on the path a value takes to get there
# (string vs. raw double), so exact-match comparison on a rounded 6-place
# coordinate flags real, matching data as "different" over a single digit
# in the sixth decimal place. A small tolerance treats coordinates as equal
# once they're within a meter of each other -- close enough to be the same
# point, while still catching a coordinate that's actually wrong (which
# differs by hundreds of meters, not one part in a million).
COORD_TOLERANCE = 0.00001


class Command(BaseCommand):
    help = "Compare the live database against seed_demo_data.py and report drift."

    def handle(self, *args, **options):
        total = 0
        total += self._check_buildings()
        total += self._check_categories()
        total += self._check_parking()
        total += self._check_resources()
        total += self._check_users()

        self.stdout.write("")
        if total == 0:
            self.stdout.write(self.style.SUCCESS("No drift found."))
        else:
            self.stdout.write(self.style.WARNING(f"{total} field(s) out of sync with the file."))
            self.stdout.write(
                "Fix by updating the row directly, or delete it and re-run "
                "seed_demo so it picks up the current file."
            )

    def _diff(self, label, db_obj, row, fields):
        """Compare `fields` between a DB object and its source dict row.
        Returns the count of mismatches, printing each one found."""
        count = 0
        for field in fields:
            expected = row.get(field)
            actual = getattr(db_obj, field, None)
            # Normalize: file may store a related object's name (str) where
            # the DB holds the related object itself.
            if hasattr(actual, "name"):
                actual = actual.name
            # Normalize: coordinates within ~1m of each other are the same
            # point -- see COORD_TOLERANCE above for why exact rounding
            # match is the wrong comparison here.
            if field in ("latitude", "longitude") and expected is not None and actual is not None:
                if abs(float(expected) - float(actual)) < COORD_TOLERANCE:
                    continue
            if expected != actual and not (expected in (None, "") and actual in (None, "")):
                self.stdout.write(
                    f"  [DRIFT] {label} — {field}: " f"file says {expected!r}, db has {actual!r}"
                )
                count += 1
        return count

    def _check_buildings(self):
        self.stdout.write("Checking buildings...")
        count = 0
        for row in BUILDINGS:
            try:
                obj = Building.objects.get(name=row["name"])
            except Building.DoesNotExist:
                self.stdout.write(f"  [MISSING] Building not in db: {row['name']}")
                count += 1
                continue
            count += self._diff(
                f"Building '{row['name']}'",
                obj,
                row,
                ["campus_number", "latitude", "longitude", "building_type", "arcgis_objectid"],
            )
        return count

    def _check_categories(self):
        self.stdout.write("Checking categories...")
        count = 0
        for row in CATEGORIES:
            try:
                obj = Category.objects.get(name=row["name"])
            except Category.DoesNotExist:
                self.stdout.write(f"  [MISSING] Category not in db: {row['name']}")
                count += 1
                continue
            count += self._diff(f"Category '{row['name']}'", obj, row, ["rank_tier", "icon_key"])
        return count

    def _check_parking(self):
        self.stdout.write("Checking parking facilities...")
        count = 0
        for row in PARKING_FACILITIES:
            try:
                obj = ParkingFacility.objects.get(name=row["name"])
            except ParkingFacility.DoesNotExist:
                self.stdout.write(f"  [MISSING] ParkingFacility not in db: {row['name']}")
                count += 1
                continue
            count += self._diff(
                f"ParkingFacility '{row['name']}'",
                obj,
                row,
                ["facility_type", "permit_type", "total_spaces", "latitude", "longitude"],
            )
        return count

    def _check_resources(self):
        self.stdout.write("Checking resources...")
        count = 0
        for row in RESOURCES:
            try:
                obj = Resource.objects.get(name=row["name"])
            except Resource.DoesNotExist:
                self.stdout.write(f"  [MISSING] Resource not in db: {row['name']}")
                count += 1
                continue
            count += self._diff(f"Resource '{row['name']}'", obj, row, ["building", "floor"])
            expected_cats = set(row.get("categories", []))
            actual_cats = set(obj.categories.values_list("name", flat=True))
            if expected_cats != actual_cats:
                self.stdout.write(
                    f"  [DRIFT] Resource '{row['name']}' — categories: "
                    f"file says {expected_cats}, db has {actual_cats}"
                )
                count += 1
        return count

    def _check_users(self):
        self.stdout.write("Checking test users...")
        count = 0
        for row in TEST_USERS:
            try:
                user = User.objects.get(username=row["username"])
            except User.DoesNotExist:
                self.stdout.write(f"  [MISSING] User not in db: {row['username']}")
                count += 1
                continue
            profile = getattr(user, "profile", None)
            actual_id = profile.student_id if profile else None
            if actual_id != row["student_id"]:
                self.stdout.write(
                    f"  [DRIFT] User '{row['username']}' — student_id: "
                    f"file says {row['student_id']!r}, db has {actual_id!r}"
                )
                count += 1
        return count

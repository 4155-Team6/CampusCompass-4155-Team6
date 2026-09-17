"""
Seed the database with demo data for the team meeting.

Loads the real-buildings/real-parking/mixed-resources dataset from
seed_demo_data.py. Safe to run more than once — uses get_or_create throughout,
so re-running just confirms everything is present rather than duplicating it.

Usage:
    python manage.py seed_demo
"""

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from resources.models import Building, Category, ParkingFacility, Resource, StudentProfile
from resources.seed_demo_data import (
    BUILDINGS,
    CATEGORIES,
    PARKING_FACILITIES,
    RESOURCES,
    SAMPLE_TIPS,
    TEST_USERS,
)

User = get_user_model()


class Command(BaseCommand):
    help = "Seed the database with real-building demo data for the team meeting."

    def handle(self, *args, **options):
        categories = self._seed_categories()
        buildings = self._seed_buildings()
        self._seed_parking()
        self._seed_resources(buildings, categories)
        users = self._seed_users()
        self._seed_tips(users)

        self.stdout.write(self.style.SUCCESS("Demo data seeded."))

    def _seed_categories(self):
        result = {}
        for row in CATEGORIES:
            category, created = Category.objects.get_or_create(
                name=row["name"],
                defaults={
                    "rank_tier": row["rank_tier"],
                    "icon_key": row["icon_key"],
                },
            )
            result[row["name"]] = category
            self._log(created, "category", category.name)
        return result

    def _seed_buildings(self):
        result = {}
        for row in BUILDINGS:
            building, created = Building.objects.get_or_create(
                name=row["name"],
                defaults={
                    "campus_number": row.get("campus_number", ""),
                    "latitude": row["latitude"],
                    "longitude": row["longitude"],
                    "building_type": row.get("building_type", ""),
                    "description": row.get("description", ""),
                    "arcgis_objectid": row.get("arcgis_objectid"),
                },
            )
            result[row["name"]] = building
            self._log(created, "building", building.name)
        return result

    def _seed_parking(self):
        for row in PARKING_FACILITIES:
            facility, created = ParkingFacility.objects.get_or_create(
                name=row["name"],
                defaults={
                    "facility_type": row["facility_type"],
                    "permit_type": row["permit_type"],
                    "total_spaces": row["total_spaces"],
                    "occupied_spaces": row["occupied_spaces"],
                    "rate_details": row["rate_details"],
                    "latitude": row["latitude"],
                    "longitude": row["longitude"],
                },
            )
            self._log(created, "parking facility", facility.name)

    def _seed_resources(self, buildings, categories):
        for row in RESOURCES:
            building = buildings.get(row["building"]) if row.get("building") else None

            defaults = {
                "floor": row.get("floor") or "",
                "description": row.get("description", ""),
                "building": building,
            }
            # Standalone resources (no building) carry their own coordinates.
            if building is None:
                defaults["latitude"] = row["latitude"]
                defaults["longitude"] = row["longitude"]
            else:
                # Attached resources default to the building's coordinates
                # unless the row specifies its own.
                defaults["latitude"] = row.get("latitude", building.latitude)
                defaults["longitude"] = row.get("longitude", building.longitude)

            resource, created = Resource.objects.get_or_create(
                name=row["name"],
                defaults=defaults,
            )
            if created:
                resource.categories.set([categories[name] for name in row["categories"]])
            self._log(created, "resource", resource.name)

    def _seed_users(self):
        result = {}
        for row in TEST_USERS:
            user, created = User.objects.get_or_create(
                username=row["username"],
                defaults={
                    "first_name": row["first_name"],
                    "last_name": row["last_name"],
                },
            )
            if created:
                user.set_unusable_password()
                user.save()

            StudentProfile.objects.get_or_create(
                user=user,
                defaults={"student_id": row["student_id"]},
            )

            result[row["username"]] = user
            self._log(created, "test user", user.username)
        return result

    def _seed_tips(self, users):
        if not hasattr(Resource, "tip_set"):
            for row in SAMPLE_TIPS:
                self.stdout.write(
                    f"  [skipped] tip: Tip model not yet built (Phase 5) " f"— on {row['resource']}"
                )
            return

        for row in SAMPLE_TIPS:
            try:
                resource = Resource.objects.get(name=row["resource"])
            except Resource.DoesNotExist:
                self.stdout.write(
                    self.style.WARNING(f"  skip tip: resource '{row['resource']}' not found")
                )
                continue

            user = users.get(row["user"])
            if user is None:
                self.stdout.write(self.style.WARNING(f"  skip tip: user '{row['user']}' not found"))
                continue

            # Tip has no natural unique key here; guard against duplicates
            # on re-run by checking user+resource+text together.
            exists = resource.tip_set.filter(user=user, text=row["text"]).exists()
            if exists:
                self._log(False, "tip", f"on {resource.name}")
                continue

            resource.tip_set.create(
                user=user,
                text=row["text"],
                availability_signal=row["availability_signal"],
            )
            self._log(True, "tip", f"on {resource.name}")

    def _log(self, created, kind, name):
        marker = "created" if created else "exists "
        self.stdout.write(f"  [{marker}] {kind}: {name}")

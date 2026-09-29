"""
Print the Near Me ranking from a building, showing each score's inputs.

A demo and debugging aid for resources/ranking.py until the map's Near Me
control exists. Starting from a building stands in for the user's location.

Usage:
    python manage.py rank_nearby Atkins
    python manage.py rank_nearby Atkins --category Food --limit 5
"""

from django.core.management.base import BaseCommand, CommandError

from resources.models import Building, Resource
from resources.ranking import rank_resources


class Command(BaseCommand):
    help = "Rank resources by Near Me score from a building's location."

    def add_arguments(self, parser):
        parser.add_argument(
            "building", help="Building name (case-insensitive, partial match allowed)"
        )
        parser.add_argument("--category", help="Only rank resources in this category")
        parser.add_argument(
            "--limit", type=int, default=10, help="How many results to show (default 10)"
        )

    def handle(self, *args, **options):
        if options["limit"] < 1:
            raise CommandError("--limit must be at least 1.")
        matches = Building.objects.filter(name__icontains=options["building"])
        exact = matches.filter(name__iexact=options["building"])
        if exact.exists():
            matches = exact
        if not matches.exists():
            raise CommandError(f"No building matches {options['building']!r}.")
        if matches.count() > 1:
            names = ", ".join(matches.values_list("name", flat=True))
            raise CommandError(f"{options['building']!r} matches several buildings: {names}.")
        building = matches.get()

        resources = Resource.objects.all()
        if options["category"]:
            resources = resources.filter(categories__name__iexact=options["category"]).distinct()

        ranked = rank_resources(
            building.latitude, building.longitude, resources=resources, limit=options["limit"]
        )
        if not ranked:
            self.stdout.write("No resources to rank.")
            return

        self.stdout.write(f"Near Me from {building.name}:\n")
        self.stdout.write(
            f"{'#':>2}  {'score':>6}  {'tier':>4}  {'walk':>7}  {'status':<6}  resource"
        )
        for place, r in enumerate(ranked, start=1):
            where = r.resource.building.name if r.resource.building else "outdoors"
            status = "closed" if r.is_closed else (r.availability or "-")
            self.stdout.write(
                f"{place:>2}  {r.score:>6.1f}  {r.tier:>4}  {r.walk_minutes:>4.1f} min  {status:<6}  "
                f"{r.resource.name} ({where})"
            )

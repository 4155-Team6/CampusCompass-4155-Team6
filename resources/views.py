"""Views for the public campus map (Phase 3, Group B).

The map page is a single server-rendered template. Everything the map needs —
categories, buildings, resources — is serialised once here and embedded in the
page with ``json_script``, so the browser makes no follow-up API calls. At
campus scale (tens of buildings, low hundreds of resources) one inline payload
is simpler and faster than a separate endpoint; if the dataset outgrows that,
``map_payload`` can be served from a JSON view unchanged.
"""

from django.shortcuts import render

from .models import Building, Category, Resource


def map_payload() -> dict:
    """Return the map's data as plain JSON-serialisable structures.

    Coordinates are converted from ``Decimal`` to ``float`` here because
    Leaflet takes numbers. Resources carry ``building_id`` (``None`` for
    standalone resources — an expected state, see ``Resource.building``) rather
    than being nested under buildings, so the client can index them either
    way without the payload repeating any row.
    """
    categories = [
        {
            "id": category.id,
            "name": category.name,
            "icon_key": category.icon_key,
        }
        for category in Category.objects.all()
    ]

    buildings = [
        {
            "id": building.id,
            "name": building.name,
            "campus_number": building.campus_number,
            "building_type": building.building_type,
            "hours": building.hours,
            "description": building.description,
            "lat": float(building.latitude),
            "lng": float(building.longitude),
        }
        for building in Building.objects.all()
    ]

    resources = [
        {
            "id": resource.id,
            "name": resource.name,
            "building_id": resource.building_id,
            "category_ids": [category.id for category in resource.categories.all()],
            "floor": resource.floor,
            "hours": resource.hours,
            "description": resource.description,
            "lat": float(resource.latitude),
            "lng": float(resource.longitude),
        }
        for resource in Resource.objects.prefetch_related("categories")
    ]

    return {"categories": categories, "buildings": buildings, "resources": resources}


def campus_map(request):
    """Render the campus map with its data embedded."""
    return render(request, "resources/map.html", {"map_data": map_payload()})

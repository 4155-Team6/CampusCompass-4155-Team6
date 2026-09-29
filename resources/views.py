"""Views for the public campus map (Phase 3, Group B).

The map page is a single server-rendered template. Everything the map needs —
categories, buildings, resources — is serialised once here and embedded in the
page with ``json_script``, so drawing the map needs no follow-up API calls
(only the Near Me ranking, ``near_me``, is fetched on demand). At
campus scale (tens of buildings, low hundreds of resources) one inline payload
is simpler and faster than a separate endpoint; if the dataset outgrows that,
``map_payload`` can be served from a JSON view unchanged.
"""

import math

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_safe

from .clubs import register_club
from .forms import ClubRegistrationForm
from .models import Building, Category, Resource
from .ranking import rank_resources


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


NEAR_ME_LIMIT = 20


def _json_error(message, status=400):
    return JsonResponse({"error": message}, status=status)


@require_safe
def near_me(request):
    """Ranked resources near a starting point, as JSON (Phase 4 Near Me).

    The starting point is either the browser's location (``lat`` and ``lng``)
    or, when location is denied or unavailable, a building (``building``, an
    id). Repeating ``category`` limits the ranking to those category ids, so
    the results follow the map's active filter chips.
    """
    building_id = request.GET.get("building")
    if building_id:
        try:
            building = Building.objects.get(pk=int(building_id))
        except (ValueError, Building.DoesNotExist):
            return _json_error("Unknown building.", status=404)
        lat, lng = building.latitude, building.longitude
        origin = {"type": "building", "id": building.id, "name": building.name}
    else:
        try:
            lat = float(request.GET["lat"])
            lng = float(request.GET["lng"])
        except (KeyError, ValueError):
            return _json_error("Send lat and lng, or a building id.")
        if not (
            math.isfinite(lat) and math.isfinite(lng) and -90 <= lat <= 90 and -180 <= lng <= 180
        ):
            return _json_error("lat or lng is out of range.")
        origin = {"type": "location"}

    resources = Resource.objects.all()
    try:
        category_ids = [int(value) for value in request.GET.getlist("category")]
    except ValueError:
        return _json_error("category must be a category id.")
    if category_ids:
        resources = resources.filter(categories__id__in=category_ids).distinct()

    ranked = rank_resources(lat, lng, resources=resources, limit=NEAR_ME_LIMIT)
    return JsonResponse(
        {
            "origin": origin,
            "results": [
                {
                    "id": r.resource.id,
                    "name": r.resource.name,
                    "building_id": r.resource.building_id,
                    "score": round(r.score, 1),
                    "tier": r.tier,
                    "distance_miles": round(r.distance_miles, 2),
                    "walk_minutes": round(r.walk_minutes, 1),
                    "availability": r.availability,
                    "is_closed": r.is_closed,
                }
                for r in ranked
            ],
        }
    )


def register_club_view(request):
    """Show the club registration form and create a pending club on submit.

    Registration requires a signed-in user: ``register_club`` needs a
    ``submitted_by`` to seed the rank-1 president (``ensure_president`` is a
    permanent no-op without one, even after approval), and the submission
    rate limiter only throttles per-user, so a ``None`` submitter would both
    leave a club permanently unmanageable and bypass the 25-per-7-days cap
    entirely. There is no login page yet (Phase 5 Task 1 auth is unbuilt), so
    anonymous visitors are turned away with a plain-language message rather
    than redirected to a URL that doesn't exist.

    The duplicate-name check raises ``ValidationError`` from
    ``register_club``, surfaced as a form error rather than a 500.
    """
    if not request.user.is_authenticated:
        messages.error(request, "You need to be signed in to register a club.")
        return redirect("landing")

    if request.method == "POST":
        form = ClubRegistrationForm(request.POST)
        if form.is_valid():
            try:
                register_club(user=request.user, name=form.cleaned_data["name"])
            except ValidationError as error:
                form.add_error(None, error)
            else:
                messages.success(request, "Club submitted for approval.")
                return redirect("landing")
    else:
        form = ClubRegistrationForm()
    return render(request, "resources/club_register.html", {"form": form})

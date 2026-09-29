"""Views for the public campus map (Phase 3, Group B).

The map page is a single server-rendered template. Everything the map needs —
categories, buildings, resources — is serialised once here and embedded in the
page with ``json_script``, so the browser makes no follow-up API calls. At
campus scale (tens of buildings, low hundreds of resources) one inline payload
is simpler and faster than a separate endpoint; if the dataset outgrows that,
``map_payload`` can be served from a JSON view unchanged.
"""

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import redirect, render

from .clubs import register_club
from .forms import ClubRegistrationForm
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


def register_club_view(request):
    """Show the club registration form and create a pending club on submit.

    Anonymous submissions are allowed (``submitted_by`` is nullable) but get
    no president assigned, since ``ensure_president`` no-ops without a
    submitter. The rate limit and duplicate-name check both raise
    ``ValidationError`` from ``register_club``/``assert_can_submit``; either
    is surfaced as a form error rather than a 500.
    """
    if request.method == "POST":
        form = ClubRegistrationForm(request.POST)
        if form.is_valid():
            user = request.user if request.user.is_authenticated else None
            try:
                register_club(user=user, name=form.cleaned_data["name"])
            except ValidationError as error:
                form.add_error(None, error)
            else:
                messages.success(request, "Club submitted for approval.")
                return redirect("landing")
    else:
        form = ClubRegistrationForm()
    return render(request, "resources/club_register.html", {"form": form})

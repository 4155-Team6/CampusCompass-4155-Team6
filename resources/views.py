"""Views for the public campus map (Phase 3, Group B).

The map page is a single server-rendered template. Everything the map needs —
categories, buildings, resources — is serialised once here and embedded in the
page with ``json_script``, so the browser makes no follow-up API calls. At
campus scale (tens of buildings, low hundreds of resources) one inline payload
is simpler and faster than a separate endpoint; if the dataset outgrows that,
``map_payload`` can be served from a JSON view unchanged.
"""

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render

from .clubs import (
    add_member,
    approve_join_request,
    leave_club,
    register_club,
    remove_member,
    request_to_join,
    user_has_club_permission,
)
from .forms import AddMemberForm, ClubRegistrationForm
from .models import Building, Category, Club, ClubMembership, Resource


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


def _require_signed_in(request):
    if request.user.is_authenticated:
        return None
    messages.error(request, "You need to be signed in to do that.")
    return redirect("landing")


def club_detail(request, club_id):
    club = get_object_or_404(Club.objects.visible(), pk=club_id)
    membership = None
    if request.user.is_authenticated:
        membership = ClubMembership.objects.filter(user=request.user, club=club).first()
    can_approve = user_has_club_permission(request.user, club, "can_approve_members")
    can_manage = user_has_club_permission(request.user, club, "can_manage_members")
    pending = (
        club.memberships.filter(status=ClubMembership.Status.REQUESTED).select_related("user")
        if can_approve
        else []
    )
    active = (
        club.memberships.filter(status=ClubMembership.Status.ACTIVE).select_related("user", "role")
        if can_manage or can_approve
        else []
    )
    return render(
        request,
        "resources/club_detail.html",
        {
            "club": club,
            "membership": membership,
            "can_approve": can_approve,
            "can_manage": can_manage,
            "pending_requests": pending,
            "active_members": active,
            "add_form": AddMemberForm() if can_manage else None,
            "member_status": ClubMembership.Status,
        },
    )


def club_join(request, club_id):
    bounced = _require_signed_in(request)
    if bounced:
        return bounced
    club = get_object_or_404(Club.objects.visible(), pk=club_id)
    if request.method == "POST":
        try:
            request_to_join(user=request.user, club=club)
            messages.success(request, "Join request sent.")
        except ValidationError as error:
            messages.error(request, error.messages[0] if error.messages else str(error))
    return redirect("club_detail", club_id=club.pk)


def club_leave(request, club_id):
    bounced = _require_signed_in(request)
    if bounced:
        return bounced
    club = get_object_or_404(Club.objects.visible(), pk=club_id)
    if request.method == "POST":
        try:
            leave_club(user=request.user, club=club)
            messages.success(request, "You left the club.")
        except ValidationError as error:
            messages.error(request, error.messages[0] if error.messages else str(error))
    return redirect("club_detail", club_id=club.pk)


def club_add_member(request, club_id):
    bounced = _require_signed_in(request)
    if bounced:
        return bounced
    club = get_object_or_404(Club.objects.visible(), pk=club_id)
    if request.method == "POST":
        form = AddMemberForm(request.POST)
        if form.is_valid():
            try:
                add_member(actor=request.user, club=club, user=form.cleaned_data["username"])
                messages.success(request, "Member added.")
            except ValidationError as error:
                messages.error(request, error.messages[0] if error.messages else str(error))
        else:
            messages.error(request, form.errors.as_text())
    return redirect("club_detail", club_id=club.pk)


def club_approve_member(request, club_id, user_id):
    bounced = _require_signed_in(request)
    if bounced:
        return bounced
    club = get_object_or_404(Club.objects.visible(), pk=club_id)
    if request.method == "POST":
        target = get_object_or_404(get_user_model(), pk=user_id)
        try:
            approve_join_request(actor=request.user, club=club, user=target)
            messages.success(request, "Join request approved.")
        except ValidationError as error:
            messages.error(request, error.messages[0] if error.messages else str(error))
    return redirect("club_detail", club_id=club.pk)


def club_remove_member(request, club_id, user_id):
    bounced = _require_signed_in(request)
    if bounced:
        return bounced
    club = get_object_or_404(Club.objects.visible(), pk=club_id)
    if request.method == "POST":
        target = get_object_or_404(get_user_model(), pk=user_id)
        try:
            remove_member(actor=request.user, club=club, user=target)
            messages.success(request, "Member removed.")
        except ValidationError as error:
            messages.error(request, error.messages[0] if error.messages else str(error))
    return redirect("club_detail", club_id=club.pk)

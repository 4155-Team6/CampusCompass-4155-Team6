"""Views for the public campus map (Phase 3, Group B).

The map page is a single server-rendered template. Everything the map needs —
categories, buildings, resources, parking facilities — is serialised once here
and embedded in the page with ``json_script``, so drawing the map needs no
follow-up API calls (only the Near Me ranking, ``near_me``, is fetched on
demand). At campus scale (tens of buildings, low hundreds of resources) one
inline payload is simpler and faster than a separate endpoint; if the dataset
outgrows that, ``map_payload`` can be served from a JSON view unchanged.

Group D's views (sign-in, the report form and the club membership actions)
live here too. Group B supplies their templates; the logic is Group D's.
"""

import math
from datetime import timedelta
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, redirect_to_login
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_safe

from . import report_actions, report_issues, report_picker
from .access import access_now, access_snapshot, access_status_payload
from .announcements import (
    can_read_announcements,
    reported_by,
    tab_announcements,
    user_can_post_announcements,
    visible_announcements_for,
)
from .bans import active_ban
from .club_invites import (
    INVITE_DAYS,
    accept_invite,
    cancel_invite,
    decline_invite,
    invite_member,
    pending_for_club,
    pending_for_user,
)
from .club_page import build_club_page
from .club_pages import club_initials
from .clubs import (
    accept_nomination,
    approve_join_request,
    decline_join_request,
    leave_club,
    pass_nomination,
    register_club,
    remove_member,
    request_to_join,
    transfer_presidency,
    update_club_info,
    user_has_club_permission,
    user_is_club_president,
)
from .crowd import crowd_info, is_full
from .directions import directions_url
from .email_gate import unconfirmed_redirect
from .events import PAST_EVENT_MAP_WINDOW_DAYS, past_events_for, visible_events_for
from .favorites import favorite_ids as get_favorite_ids
from .forms import (
    AddMemberForm,
    ClubInfoForm,
    ClubRegistrationForm,
    ReportForm,
)
from .models import (
    Building,
    Category,
    Club,
    ClubMembership,
    Event,
    Favorite,
    ParkingFacility,
    Resource,
)
from .parking_display import parking_availability
from .ranking import rank_resources
from .request_ids import positive_int
from .seed_demo_data import TEST_ACCOUNT_PASSWORD
from .service_status import service_payload, service_status
from .tip_display import crowd_by_place, tip_summaries, tips_by_place


def map_payload(*, favorite_ids=None, viewer=None, include_past=False) -> dict:
    """Return the map's data as plain JSON-serialisable structures.

    Coordinates are converted from ``Decimal`` to ``float`` here because
    Leaflet takes numbers. Resources carry ``building_id`` (``None`` for
    standalone resources — an expected state, see ``Resource.building``) rather
    than being nested under buildings, so the client can index them either
    way without the payload repeating any row.

    ``favorite_ids`` is the signed-in viewer's ``favorites.favorite_ids()``
    result (or ``None`` for an anonymous visitor); each building, resource
    and parking entry gets an ``is_favorited`` flag from it so map.js can
    draw the star's initial state without a round trip (B-5B task 4).

    ``viewer`` is that same signed-in user (or ``None``), passed through to
    ``events.visible_events_for`` so a members-only event's pin shows only
    to someone who can actually see it (Phase 7 task 6) — not just omitted
    from ``events.py``, actually absent from this payload. Only active
    events in the coming week with a building (so a pin has coordinates)
    are included (task 10); an event with only free-text
    ``location_detail`` has no pin here, though it still appears on the
    Events tab.

    Each building and resource also carries ``tip_count`` and
    ``top_tip_type`` (Phase 10 task 8): how many active tips are attached
    to it directly, and the most severe of their types (``None`` when
    there are none) — see ``tip_display.tip_summaries``.

    Each building and resource also carries ``crowd`` ("empty", "moderate", "full" or ``None``)
    and ``crowd_age_min`` (Phase 20d): its newest live availability tip and how many minutes ago
    it was reported, from ``tip_display.crowd_by_place``. A building uses only its own tip.

    Each parking entry keeps the raw ``total_spaces`` / ``occupied_spaces``
    and adds ``availability`` (Phase 8 task 3): the simulated "N of T spaces
    free", percent full and fullness level map.js shows, or "Availability
    not tracked" for a facility without a ``total_spaces`` — see
    ``parking_display.parking_availability``.

    ``include_past`` (Phase 11 task 4) additionally lists events that
    ended within the last ``PAST_EVENT_MAP_WINDOW_DAYS`` days, from
    ``events.past_events_for`` so the viewer-visibility rule is not
    re-implemented here. Every event entry carries ``end_time`` and
    ``is_past``; upcoming ones come first, then past ones newest first.
    """
    favorite_ids = favorite_ids or {}
    # Open and in-progress reports per place, one query.
    issue_counts = report_issues.open_counts_by_place(viewer)
    # Phase 10 task 8: active tip count and most severe active tip type per
    # building and resource, from one query (tip_display.tip_summaries).
    building_tips, resource_tips = tip_summaries()
    # Phase 19e: the newest few active tips per place for the map panel, one more query.
    building_tip_texts, resource_tip_texts = tips_by_place(viewer=viewer)
    # Phase 20d: how crowded each place is right now (newest live availability tip), one more query.
    building_crowd, resource_crowd = crowd_by_place()
    no_crowd = {"crowd": None, "crowd_label": None, "crowd_age_min": None}
    no_tips = {"count": 0, "top_type": None}
    favorited_buildings = favorite_ids.get(Favorite.TargetType.BUILDING, set())
    favorited_resources = favorite_ids.get(Favorite.TargetType.RESOURCE, set())
    favorited_parking = favorite_ids.get(Favorite.TargetType.PARKING, set())

    categories = [
        {
            "id": category.id,
            "name": category.name,
            "icon_key": category.icon_key,
        }
        for category in Category.objects.all()
    ]

    # One snapshot for every building (two queries), so the map's access
    # status costs the same however many buildings there are.
    access_at = timezone.now()
    building_rows = list(Building.objects.all())
    access_snap = access_snapshot(access_at, [b.id for b in building_rows])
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
            "is_favorited": building.id in favorited_buildings,
            "tip_count": building_tips.get(building.id, no_tips)["count"],
            "top_tip_type": building_tips.get(building.id, no_tips)["top_type"],
            "tips": building_tip_texts.get(building.id, []),
            **building_crowd.get(building.id, no_crowd),
            "directions": directions_url(building.latitude, building.longitude)._asdict(),
            "known_issues": issue_counts.get(("building", building.id), 0),
            "access": access_status_payload(access_now(building, access_at, snapshot=access_snap)),
            # Phase 20f: a building with no published door schedule shows its own service hours
            # (Open now / Closed / Reservation only) instead of "Restricted"; null otherwise.
            "service": service_payload(service_status(building, access_at)),
        }
        for building in building_rows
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
            "is_favorited": resource.id in favorited_resources,
            "tip_count": resource_tips.get(resource.id, no_tips)["count"],
            "top_tip_type": resource_tips.get(resource.id, no_tips)["top_type"],
            "tips": resource_tip_texts.get(resource.id, []),
            **resource_crowd.get(resource.id, no_crowd),
            "directions": directions_url(resource.latitude, resource.longitude)._asdict(),
            "known_issues": issue_counts.get(("resource", resource.id), 0),
        }
        for resource in Resource.objects.prefetch_related("categories")
    ]

    parking = [
        {
            "id": facility.id,
            "name": facility.name,
            "facility_type": facility.facility_type,
            "permit_type": facility.permit_type,
            "total_spaces": facility.total_spaces,
            "occupied_spaces": facility.occupied_spaces,
            "rate_details": facility.rate_details,
            "lat": float(facility.latitude),
            "lng": float(facility.longitude),
            "is_favorited": facility.id in favorited_parking,
            "directions": directions_url(facility.latitude, facility.longitude)._asdict(),
            "known_issues": issue_counts.get(("parking", facility.id), 0),
            "availability": parking_availability(facility.total_spaces, facility.occupied_spaces),
        }
        for facility in ParkingFacility.objects.all()
    ]

    now = timezone.localtime()
    upcoming = (
        visible_events_for(viewer)
        .filter(
            status=Event.Status.ACTIVE,
            building__isnull=False,
            # end_time, not start_time: an event happening right now is neither
            # past (end_time < now) nor to be dropped from the map.
            end_time__gte=now,
            start_time__lte=now + timedelta(days=7),
        )
        .select_related("club", "building")
        .order_by("start_time")
    )
    event_rows = list(upcoming)
    if include_past:
        recent_past = (
            past_events_for(viewer, now=now)
            .filter(
                building__isnull=False,
                end_time__gte=now - timedelta(days=PAST_EVENT_MAP_WINDOW_DAYS),
            )
            .select_related("club", "building")
            .order_by("-end_time")
        )
        event_rows.extend(recent_past)
    events = [
        {
            "id": event.id,
            "title": event.title,
            "club_name": event.club.name if event.club_id else "Study session",
            "building_id": event.building_id,
            "start_time": event.start_time.isoformat(),
            "end_time": event.end_time.isoformat(),
            "is_past": event.end_time < now,
            "detail_url": reverse("event_detail", args=[event.id]),
        }
        for event in event_rows
    ]

    return {
        "categories": categories,
        "buildings": buildings,
        "resources": resources,
        "parking": parking,
        "events": events,
        "include_past": include_past,
        "access_as_of": access_at.isoformat(),
    }


# How many places the no-JavaScript list shows at once.
MAP_FALLBACK_SHOWN = 60


def _map_url(**params) -> str:
    """/map/ with only the non-empty parameters, URL-encoded."""
    params = {name: value for name, value in params.items() if value}
    return reverse("map") + (f"?{urlencode(params)}" if params else "")


def wants_hide_full(params) -> bool:
    """True when the request asks for the "Not full" filter: ``?hide_full=1``, or the older
    ``?notfull=1`` that links made before Phase 20d's server side still carry. Anything else is off.
    """
    return params.get("hide_full") == "1" or params.get("notfull") == "1"


def map_fallback_places(payload: dict, query: str, *, hide_full=False) -> list[dict]:
    """The places a visitor without JavaScript can open from the Resources page: buildings and
    resources whose name contains ``query`` (all of them for an empty query), built from the
    payload already computed, so no extra query. ``{"name", "sub", "url"}`` in name order, plus
    ``crowd`` (``crowd.crowd_info``, or None) for the dot. With ``hide_full`` (the "Not full"
    filter) a place whose live signal says full is left out; a place with no signal stays."""
    needle = query.lower()
    buildings = {b["id"]: b for b in payload["buildings"]}

    def listed(place):
        return needle in place["name"].lower() and not (hide_full and is_full(place.get("crowd")))

    def dot(place):
        return crowd_info(place.get("crowd"), age_minutes=place.get("crowd_age_min"))

    places = [
        {
            "name": b["name"],
            "sub": f"Building {b['campus_number']}" if b["campus_number"] else "Building",
            "url": reverse("building_detail", args=[b["id"]]),
            "crowd": dot(b),
            "known_issues": b.get("known_issues", 0),
        }
        for b in payload["buildings"]
        if listed(b)
    ]
    places += [
        {
            "name": r["name"],
            "sub": buildings[r["building_id"]]["name"] if r["building_id"] in buildings else "",
            "url": reverse("resource_detail", args=[r["id"]]),
            "crowd": dot(r),
            "known_issues": r.get("known_issues", 0),
        }
        for r in payload["resources"]
        if listed(r)
    ]
    places.sort(key=lambda place: place["name"].lower())
    return places[:MAP_FALLBACK_SHOWN]


def campus_map(request):
    """Render the campus map with its data embedded.

    Signed in, each pin's favourite star starts in the right state
    (``is_favorited`` from ``map_payload``) and map.js gets the toggle
    endpoint; signed out, it gets a login URL instead so the star links to
    sign-in rather than attempting a POST (B-5B task 4).
    """
    viewer = request.user if request.user.is_authenticated else None
    favorite_ids = get_favorite_ids(request.user) if request.user.is_authenticated else None
    payload = map_payload(favorite_ids=favorite_ids, viewer=viewer)
    payload["report_new_url"] = reverse("report_new")
    payload["favorite_toggle_url"] = reverse("favorite_toggle")
    # The map panel's tip arrows post here (0 stands in for the tip id), Phase 20c.
    payload["tip_vote_url"] = reverse("tip_vote", args=[0])
    payload["is_authenticated"] = request.user.is_authenticated
    payload["login_url"] = None if request.user.is_authenticated else reverse("login")
    query = request.GET.get("q", "").strip()
    hide_full = wants_hide_full(request.GET)
    # map.js starts its "Not full" chip from this, so the page and the script agree on first paint.
    payload["hide_full"] = hide_full
    payload["satellite"] = {
        "url": settings.MAP_SATELLITE_TILE_URL,
        "attribution": settings.MAP_SATELLITE_ATTRIBUTION,
        "max_native_zoom": settings.MAP_SATELLITE_MAX_NATIVE_ZOOM,
    }
    return render(
        request,
        "resources/map.html",
        {
            "map_data": payload,
            "fallback_query": query,
            "fallback_places": map_fallback_places(payload, query, hide_full=hide_full),
            "hide_full": hide_full,
            "hide_full_off_url": _map_url(q=query),
            "hide_full_on_url": _map_url(q=query, hide_full="1"),
        },
    )


class StudentLoginView(LoginView):
    """Student sign-in. Demo account names and the shared seed password are
    shown on the form so a midterm demo does not depend on reading setup.md.

    This is a deliberate, known tradeoff: it lets anyone who reaches the
    public site sign in as a demo account and consume its rate limit or
    churn its club memberships (flagged in
    docs/pipeline/group-b-plus-d/05-phase6-join-leave-and-login-bug-report.md,
    BUG-3). Kept anyway because the accounts are fictional, demo
    convenience outweighs it for this class project, and the team has
    chosen not to revisit it.
    """

    template_name = "registration/login.html"
    extra_context = {
        "demo_usernames": "test-0001, test-0002, test-0003",
        "demo_password": TEST_ACCOUNT_PASSWORD,
    }

    def form_valid(self, form):
        """Runs only after the password was verified (task 12): a suspended account is not signed in
        and gets the suspended page. A wrong password never reaches here, so it still just says
        "incorrect" and nobody can learn who is suspended by guessing. The 403 keeps it out of the
        failed-attempt count, which is for wrong passwords."""
        ban = active_ban(form.get_user())
        if ban is not None:
            return render(
                self.request,
                "registration/account_banned.html",
                {"ban": ban, "support_email": settings.SUPPORT_EMAIL},
                status=403,
            )
        return super().form_valid(form)


# The map filters Near Me results by category chips client-side (Phase 11 task 5),
# so the server must return more than the map shows: with only the top 20 a rarer
# category could have no match among them. map.js shows the top
# NEAR_ME_SHOWN (20) after that filtering.
NEAR_ME_LIMIT = 100


def _json_error(message, status=400):
    return JsonResponse({"error": message}, status=status)


@require_safe
def near_me(request):
    """Ranked resources near a starting point, as JSON (Phase 4 Near Me).

    The starting point is either the browser's location (``lat`` and ``lng``)
    or, when location is denied or unavailable, a building (``building``, an
    id). Repeating ``category`` limits the ranking to those category ids, so
    the results follow the map's active filter chips. ``hide_full=1`` leaves out resources whose
    live availability signal says full (the "Not full" chip); resources with no signal stay.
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

    viewer = request.user if request.user.is_authenticated else None
    # ?hide_full=1: the "Not full" filter, applied by the ranking itself (Phase 20d).
    ranked = rank_resources(
        lat,
        lng,
        resources=resources,
        limit=NEAR_ME_LIMIT,
        viewer=viewer,
        hide_full=request.GET.get("hide_full") == "1",
    )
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
                    "access_level": r.access_level,
                    "access_changes_soon": r.access_changes_soon,
                    "directions": directions_url(
                        r.resource.latitude, r.resource.longitude
                    )._asdict(),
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
    entirely. Anonymous visitors are sent to the student login page with
    ``next`` pointing back here.

    The duplicate-name check raises ``ValidationError`` from
    ``register_club``, surfaced as a form error rather than a 500.
    """
    if not request.user.is_authenticated:
        messages.error(request, "You need to be signed in to register a club.")
        return redirect_to_login(request.get_full_path())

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
    # Read-only, for the side column: this person's clubs still waiting for an admin (Phase 20l).
    waiting = Club.objects.filter(submitted_by=request.user, status=Club.Status.PENDING).order_by(
        "-created_at"
    )
    return render(
        request,
        "resources/club_register.html",
        {
            "form": form,
            "waiting_clubs": [
                {"club": club, "initials": club_initials(club.name)} for club in waiting
            ],
        },
    )


def _require_signed_in(request):
    if request.user.is_authenticated:
        return None
    messages.error(request, "You need to be signed in to do that.")
    return redirect_to_login(request.get_full_path())


@login_required
def submit_report(request):
    """Student form that creates a ``Report`` for the admin queue.

    Before saving, open reports at the place with a similar title are offered back to the student,
    who either adds their voice to one (``report_views.report_voice``) or sends theirs anyway
    (``different``). Nothing is merged for them.

    ``target`` is encoded as ``type:id`` so one dropdown can cover buildings,
    resources, and parking facilities. Query-string ``target_type`` +
    ``target_id`` (from map "Report incorrect information" links) preselect
    the matching option.
    """
    initial = {}
    target_type = request.GET.get("target_type")
    target_id = request.GET.get("target_id")
    if target_type and target_id:
        initial["target"] = f"{target_type}:{target_id}"
    # "Report again" on a fix too old to reopen: ?again= prefills the form, which then posts it
    # back as ``previous`` to link the two. The old report is not touched.
    previous = report_actions.followup_source(
        request.user, request.POST.get("previous") or request.GET.get("again")
    )
    if previous:
        initial.update(
            target=f"{previous.target_type}:{previous.target_id}",
            issue_type=previous.issue_type,
            title=previous.title,
            # Only its author wrote the description, and only they and staff may read it.
            description=previous.description if previous.user_id == request.user.pk else "",
        )

    similar = []
    if request.method == "POST":
        form = ReportForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            kind, pk = data["target"]
            if "different" not in request.POST:
                similar = report_issues.similar_reports(
                    kind, pk, data["issue_type"], data["title"], user=request.user
                )
            if not similar:
                try:
                    report_actions.create_report(
                        request.user,
                        target_type=kind,
                        target_id=pk,
                        issue_type=data["issue_type"],
                        title=data["title"],
                        description=data["description"],
                        # A different place is a different problem, so no link.
                        previous_report=(
                            previous
                            if previous and (previous.target_type, previous.target_id) == (kind, pk)
                            else None
                        ),
                    )
                except ValidationError as error:
                    form.add_error(None, error)
                else:
                    messages.success(request, "Thanks — your report is in the admin queue.")
                    return redirect("map")
    else:
        form = ReportForm(initial=initial)
    # Step 1 (Phase 19f): the place picked so far, and the search that picks one. Both read-only.
    context = report_picker.picker_context(
        request.user, request.GET.get("q"), report_picker.clean_kind(request.GET.get("kind"))
    )
    context["form"] = form
    context["similar"] = similar
    context["previous"] = previous
    context["chosen"] = report_picker.chosen_place(form["target"].value())
    return render(request, "resources/report_form.html", context)


def _forbid_without(request, club, flag):
    """Raise ``PermissionDenied`` (403) unless the viewer's role on ``club`` has
    ``flag``. Runs before any read of the target or any write (Phase 18 task 9)."""
    if not user_has_club_permission(request.user, club, flag):
        raise PermissionDenied


def _forbid_unless_president(request, club):
    """Raise ``PermissionDenied`` (403) unless the viewer is ``club``'s president."""
    if not user_is_club_president(request.user, club):
        raise PermissionDenied


def _manage_url(club, section="manage"):
    """The club page opened on one Manage section, e.g. ``/clubs/3/#manage-info``."""
    return reverse("club_detail", args=[club.pk]) + "#" + section


def _pending_invites_context(club, query):
    """The Manage tab's "Pending invites": ``pending_invites`` (narrowed by the ``iq`` search, at
    most 200) and ``pending_invite_count`` (all of them). ``query`` None means the viewer cannot
    manage members, so nothing is read."""
    if query is None:
        return {"pending_invites": [], "pending_invite_count": 0, "invite_query": ""}
    query = " ".join(query.split())[:100]
    return {
        "pending_invites": list(pending_for_club(club, query=query)[:200]),
        "pending_invite_count": pending_for_club(club).count(),
        "invite_query": query,
    }


def _club_page_context(request, club, **extra):
    """Everything ``club_detail.html`` needs, shared by ``club_detail`` and
    ``club_edit_info`` (which re-renders the page with a bound, invalid form).

    ``extra`` may carry ``club_info_form`` (a bound form to show instead of a
    fresh one) and ``initial_tab`` (the tab the page opens on, written as
    ``data-initial-tab``). The Phase 18 layout's own data (header, tabs,
    events, Manage gating) comes from ``club_page.build_club_page``.
    """
    membership = None
    if request.user.is_authenticated:
        membership = (
            ClubMembership.objects.filter(user=request.user, club=club)
            .select_related("role")
            .first()
        )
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
    announcements = list(visible_announcements_for(club, request.user))
    announcement_page, announcement_query = tab_announcements(
        announcements,
        query=request.GET.get("aq", ""),
        page=request.GET.get("ap", 1),
    )
    context = {
        "club": club,
        "membership": membership,
        "can_approve": can_approve,
        "can_manage": can_manage,
        "pending_requests": pending,
        "active_members": active,
        "add_form": AddMemberForm() if can_manage else None,
        "invite_days": INVITE_DAYS,
        "my_invite": pending_for_user(request.user, club),
        **_pending_invites_context(club, request.GET.get("iq", "") if can_manage else None),
        "member_status": ClubMembership.Status,
        "awaiting_president_confirmation": club.awaiting_president_confirmation,
        "is_nominee": bool(
            request.user.is_authenticated and club.nominated_president_id == request.user.id
        ),
        "pass_candidates": (
            club.memberships.filter(status=ClubMembership.Status.ACTIVE)
            .exclude(user=request.user)
            .select_related("user", "role")
            if (request.user.is_authenticated and club.nominated_president_id == request.user.id)
            else []
        ),
        "announcements": announcements,
        "pinned_announcement_count": sum(1 for item in announcements if item.pinned),
        "announcement_page": announcement_page,
        "announcement_query": announcement_query,
        "can_read_announcements": can_read_announcements(request.user, club),
        "reported_announcement_ids": reported_by(
            request.user, [item.pk for item in announcement_page.object_list]
        ),
        "can_post_announcements": user_can_post_announcements(request.user, club),
        "is_pending": club.status == Club.Status.PENDING,
    }
    context.update(
        build_club_page(
            club,
            request.user,
            announcements=announcements,
            member_count=club.memberships.filter(status=ClubMembership.Status.ACTIVE).count(),
            params=request.GET,
        )
    )
    club_info_form = extra.pop("club_info_form", None)
    if club_info_form is None and context["manage"]["can_edit_info"]:
        club_info_form = ClubInfoForm(instance=club)
    context["club_info_form"] = club_info_form
    # A search or page of announcements reloads the page: open on that tab, not on About.
    if request.GET.get("aq") or request.GET.get("ap"):
        context["initial_tab"] = "announcements"
    # Likewise a search or tab inside the Manage lists reloads onto the Manage tab.
    if any(request.GET.get(name) for name in ("mq", "mf", "eq", "et")):
        context["initial_tab"] = "manage"
    context.update(extra)
    return context


def club_detail(request, club_id):
    """The club page. Approved clubs for everyone; a pending club only for the
    student who submitted it (read-only, with a banner; Phase 18 task 8). A
    rejected club is a 404 for everyone."""
    visible = Q(status=Club.Status.APPROVED)
    if request.user.is_authenticated:
        visible |= Q(status=Club.Status.PENDING, submitted_by_id=request.user.id)
    club = get_object_or_404(Club.objects.filter(visible), pk=club_id)
    return render(request, "resources/club_detail.html", _club_page_context(request, club))


def club_edit_info(request, club_id):
    """Save the Manage tab's club info form (Phase 18 task 9).

    Signed out: login. Not approved: 404. No ``can_edit_club_info``: 403.
    A GET goes back to the section. An invalid form re-renders the club page
    (200) with the errors and the Manage tab open; the bound form gets its own
    copy of the club, so a rejected value never shows in the header.
    """
    bounced = _require_signed_in(request)
    if bounced:
        return bounced
    club = get_object_or_404(Club.objects.visible(), pk=club_id)
    _forbid_without(request, club, "can_edit_club_info")
    if request.method != "POST":
        return redirect(_manage_url(club, "manage-info"))
    form = ClubInfoForm(request.POST, instance=Club.objects.get(pk=club.pk))
    if form.is_valid():
        try:
            update_club_info(actor=request.user, club=club, **form.cleaned_data)
        except ValidationError as error:
            messages.error(request, error.messages[0] if error.messages else str(error))
        else:
            messages.success(request, "Club info saved.")
        return redirect(_manage_url(club, "manage-info"))
    context = _club_page_context(request, club, club_info_form=form, initial_tab="manage")
    return render(request, "resources/club_detail.html", context)


def club_join(request, club_id):
    bounced = _require_signed_in(request)
    if bounced:
        return bounced
    club = get_object_or_404(Club.objects.visible(), pk=club_id)
    if request.method == "POST":
        if (unconfirmed := unconfirmed_redirect(request)) is not None:
            return unconfirmed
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


def club_invite_member(request, club_id):
    """ "Invite a student": the officer picks someone, who gets an invite to accept or decline. A
    student who had already asked to join is approved instead, and the officer is told."""
    bounced = _require_signed_in(request)
    if bounced:
        return bounced
    club = get_object_or_404(Club.objects.visible(), pk=club_id)
    _forbid_without(request, club, "can_manage_members")
    if request.method == "POST":
        form = AddMemberForm(request.POST)
        if form.is_valid():
            target = form.cleaned_data["username"]
            try:
                result = invite_member(actor=request.user, club=club, user=target)
            except ValidationError as error:
                messages.error(request, error.messages[0] if error.messages else str(error))
            else:
                name = target.get_full_name() or target.username
                if result.outcome == "approved_request":
                    messages.success(
                        request,
                        f"{name} had already asked to join, so their request was approved. "
                        "They are a member now.",
                    )
                else:
                    messages.success(
                        request,
                        f"Invite sent to {name}. It works for {INVITE_DAYS} days.",
                    )
        else:
            messages.error(request, form.errors.as_text())
    return redirect(_manage_url(club, "manage-members"))


def _answer_invite(request, club_id, invite_id, action, success):
    bounced = _require_signed_in(request)
    if bounced:
        return bounced
    club = get_object_or_404(Club.objects.visible(), pk=club_id)
    if request.method == "POST":
        try:
            action(user=request.user, invite_id=invite_id)
        except ValidationError as error:
            messages.error(request, error.messages[0] if error.messages else str(error))
        else:
            messages.success(request, success.format(club=club.name))
    return redirect("club_detail", club_id=club.pk)


def club_invite_accept(request, club_id, invite_id):
    return _answer_invite(request, club_id, invite_id, accept_invite, "You joined {club}.")


def club_invite_decline(request, club_id, invite_id):
    return _answer_invite(
        request, club_id, invite_id, decline_invite, "You declined the invite to {club}."
    )


def club_invite_cancel(request, club_id, invite_id):
    bounced = _require_signed_in(request)
    if bounced:
        return bounced
    club = get_object_or_404(Club.objects.visible(), pk=club_id)
    _forbid_without(request, club, "can_manage_members")
    if request.method == "POST":
        try:
            cancel_invite(actor=request.user, club=club, invite_id=invite_id)
        except ValidationError as error:
            messages.error(request, error.messages[0] if error.messages else str(error))
        else:
            messages.success(request, "Invite cancelled.")
    return redirect(_manage_url(club, "manage-invites"))


def club_approve_member(request, club_id, user_id):
    bounced = _require_signed_in(request)
    if bounced:
        return bounced
    club = get_object_or_404(Club.objects.visible(), pk=club_id)
    _forbid_without(request, club, "can_approve_members")
    if request.method == "POST":
        target = get_object_or_404(get_user_model(), pk=user_id)
        try:
            approve_join_request(actor=request.user, club=club, user=target)
            messages.success(request, "Join request approved.")
        except ValidationError as error:
            messages.error(request, error.messages[0] if error.messages else str(error))
    return redirect(_manage_url(club, "manage-requests"))


def club_decline_member(request, club_id, user_id):
    bounced = _require_signed_in(request)
    if bounced:
        return bounced
    club = get_object_or_404(Club.objects.visible(), pk=club_id)
    _forbid_without(request, club, "can_approve_members")
    if request.method == "POST":
        target = get_object_or_404(get_user_model(), pk=user_id)
        try:
            decline_join_request(actor=request.user, club=club, user=target)
            messages.success(request, "Join request declined.")
        except ValidationError as error:
            messages.error(request, error.messages[0] if error.messages else str(error))
    return redirect(_manage_url(club, "manage-requests"))


def club_remove_member(request, club_id, user_id):
    bounced = _require_signed_in(request)
    if bounced:
        return bounced
    club = get_object_or_404(Club.objects.visible(), pk=club_id)
    if user_id != request.user.pk:
        # Removing yourself is Group D's leave path and needs no flag.
        _forbid_without(request, club, "can_manage_members")
    if request.method == "POST":
        target = get_object_or_404(get_user_model(), pk=user_id)
        try:
            remove_member(actor=request.user, club=club, user=target)
            messages.success(request, "Member removed.")
        except ValidationError as error:
            messages.error(request, error.messages[0] if error.messages else str(error))
    return redirect(_manage_url(club, "manage-members"))


def club_transfer_submit(request, club_id):
    bounced = _require_signed_in(request)
    if bounced:
        return bounced
    club = get_object_or_404(Club.objects.visible(), pk=club_id)
    _forbid_unless_president(request, club)
    if request.method == "POST":
        target = get_object_or_404(
            get_user_model(), pk=positive_int(request.POST.get("new_president")) or 0
        )
        try:
            transfer_presidency(actor=request.user, club=club, user=target)
            messages.success(request, "Presidency transferred.")
        except ValidationError as error:
            messages.error(request, error.messages[0] if error.messages else str(error))
    return redirect("club_detail", club_id=club.pk)


def club_accept_nomination(request, club_id):
    bounced = _require_signed_in(request)
    if bounced:
        return bounced
    club = get_object_or_404(Club.objects.visible(), pk=club_id)
    if request.method == "POST":
        try:
            accept_nomination(user=request.user, club=club)
            messages.success(request, "You are now president.")
        except ValidationError as error:
            messages.error(request, error.messages[0] if error.messages else str(error))
    return redirect("club_detail", club_id=club.pk)


def club_pass_nomination(request, club_id):
    bounced = _require_signed_in(request)
    if bounced:
        return bounced
    club = get_object_or_404(Club.objects.visible(), pk=club_id)
    if request.method == "POST":
        target = get_object_or_404(
            get_user_model(), pk=positive_int(request.POST.get("to_user")) or 0
        )
        try:
            pass_nomination(user=request.user, club=club, to_user=target)
            messages.success(request, "Nomination passed on.")
        except ValidationError as error:
            messages.error(request, error.messages[0] if error.messages else str(error))
    return redirect("club_detail", club_id=club.pk)

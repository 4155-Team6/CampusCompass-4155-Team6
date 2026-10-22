"""Student-facing pages (Group B): nav placeholders, profile, place detail
pages, and the Phase 5 page shells (Saved sections, notifications).

Club screens live in ``resources/club_pages.py``. Sign-in, sign-out and the
"Report a problem" form are Group D's views (``StudentLoginView`` and
``LogoutView`` in ``campus_compass/urls.py``, ``submit_report`` in
``resources/views.py``); Group B only supplies their templates and links to
them.

The profile's submission count comes from Group D's
``rate_limit.collect_submission_times``, so it always agrees with the limit
the site enforces.

Students are never shown a Near Me score or the structured
``typical_open_time`` / ``typical_close_time`` fields; detail pages show the
free-text ``hours`` field, plus (Phase 13 task 5) the building's door access
from Group A's ``access.access_now`` worded by ``access_display`` — which
never prints clock times for the typical-hours fallback.

Tip submission (B-5B task 1), the favourite toggle (B-5B task 3) and the
Saved view (B-5B task 5) are implemented against Group A's ``create_tip``
and ``favorites_for``/``toggle_favorite`` (``resources/tips.py``,
``resources/favorites.py``), per
docs/pipeline/group-b/07-pwa-and-phase6-plan.md §4.2 B-5B. ``favorite_toggle``
below also serves the map's popup/panel stars (``static/resources/map.js``)
over fetch, returning JSON instead of redirecting when asked to.

Phase 10 task 7 (Group B) extends tips to both detail pages: a typed tip
form, a type filter, and Confirm/Resolved votes through Group A's
``cast_vote``. Display shaping lives in ``resources/tip_display.py``.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST, require_safe

from .access import access_now
from .access_display import access_display
from .club_pages import can_see_members
from .directions import directions_for, prefers_apple_maps
from .events import (
    session_counts_for_building,
    studying_friends_at_building,
    upcoming_events_at_resource,
)
from .favorites import favorite_ids, favorites_for, toggle_favorite
from .models import (
    Building,
    Club,
    ClubMembership,
    Favorite,
    NotificationState,
    Resource,
    Tip,
)
from .notifications import updates_for
from .rate_limit import SUBMISSION_CAP, collect_submission_times
from .student_forms import TipForm
from .tip_display import tips_for_page
from .tips import cast_vote, create_tip

NOTIFICATION_PAGE_SIZE = 20


def saved_view(request):
    """The Saved tab: a signed-in student's favourited buildings and
    resources, newest-favourited-first (``favorites_for``).

    Not login-protected: it is a nav tab, so an anonymous visitor sees a
    sign-in prompt instead of being redirected away, same as the Profile
    tab. Parking is left off this page on purpose (plan Q12 hold) even
    though ``toggle_favorite`` and the ``Favorite`` model both support it.
    """
    if not request.user.is_authenticated:
        return render(request, "resources/saved.html")
    favorites = favorites_for(request.user)
    return render(
        request,
        "resources/saved.html",
        {
            "buildings": favorites[Favorite.TargetType.BUILDING],
            "resources": favorites[Favorite.TargetType.RESOURCE],
        },
    )


def profile(request):
    """The Profile tab: sign in when signed out; account, submissions and clubs when signed in.

    Signing in and out lives here rather than in the nav (owner decision), so
    an anonymous visitor gets a sign-in prompt instead of a redirect, like the
    Saved tab.

    "My clubs" lists memberships of approved clubs only. Registering a club
    makes the submitter its active president straight away (Group D's
    ``register_club``), so without this filter a pending or rejected club
    would show up twice, once here and once under "Clubs I registered",
    which is where its approval state is explained.

    Each club name links to its club page. Clubs where the user may approve
    or manage members (``club_pages.can_see_members``, Group D's rule) also
    get a "Manage" link to the club page's Manage section.
    """
    user = request.user
    if not user.is_authenticated:
        return render(request, "resources/profile.html")
    memberships = (
        ClubMembership.objects.filter(user=user, club__in=Club.objects.visible())
        .select_related("club", "role")
        .order_by("club__name")
    )
    # Which clubs get a "Manage" link: Group D's permission rule, via club_pages.
    manage_link_club_ids = {m.club_id for m in memberships if can_see_members(user, m.club)}
    registered_clubs = Club.objects.filter(submitted_by=user).order_by("name")
    return render(
        request,
        "resources/profile.html",
        {
            "memberships": memberships,
            "manage_link_club_ids": manage_link_club_ids,
            "registered_clubs": registered_clubs,
            "submissions_used": len(collect_submission_times(user)),
            "submission_cap": SUBMISSION_CAP,
        },
    )


def _tip_context(request, tips, tip_form):
    """The tip section shared by both detail pages (Phase 10 task 7): the
    form, the type filter (``?type=``) and the active tips with their vote
    counts. ``tips`` is that page's ``Tip`` queryset."""
    selected_type = request.GET.get("type", "")
    if selected_type not in Tip.TipType.values:
        selected_type = ""
    return {
        "tip_form": tip_form,
        "tips": tips_for_page(tips, tip_type=selected_type or None),
        "tip_type_choices": Tip.TipType.choices,
        "selected_tip_type": selected_type,
    }


def _directions_context(request, place):
    """The Directions button's data (Phase 12 task 1): the place's Google and
    Apple Maps URLs, or None (no button), and which one leads (iOS: Apple)."""
    return {
        "directions": directions_for(place),
        "apple_first": prefers_apple_maps(request.META.get("HTTP_USER_AGENT")),
    }


def _access_context(building, heading="Access"):
    """The access block's data (Phase 13 task 5) for ``building``, or no
    block (``access`` None) for a resource with no building. Group A's
    ``access_now`` decides the level; ``access_display`` only words it."""
    if building is None:
        return {"access": None}
    at = timezone.now()
    return {
        "access": access_display(
            access_now(building, at), at=at, schedule_status=building.access_schedule_status
        ),
        "access_heading": heading,
        "access_source_url": building.access_source_url,
    }


def _render_building(request, building, tip_form):
    resources = building.resources.prefetch_related("categories").order_by("name")
    is_favorited = False
    if request.user.is_authenticated:
        is_favorited = building.pk in favorite_ids(request.user)[Favorite.TargetType.BUILDING]
    context = {
        "building": building,
        "resources": resources,
        "is_favorited": is_favorited,
        "session_counts": session_counts_for_building(building),
        "studying_friends": list(studying_friends_at_building(request.user, building)),
    }
    context.update(_directions_context(request, building))
    context.update(_access_context(building))
    context.update(_tip_context(request, building.tips.all(), tip_form))
    return render(request, "resources/building_detail.html", context)


def _render_resource(request, resource, tip_form):
    is_favorited = False
    if request.user.is_authenticated:
        is_favorited = resource.pk in favorite_ids(request.user)[Favorite.TargetType.RESOURCE]
    context = {"resource": resource, "is_favorited": is_favorited}
    context.update(_directions_context(request, resource))
    context.update(_access_context(resource.building, heading="Building access"))
    context.update(_tip_context(request, resource.tip_set.all(), tip_form))
    context["upcoming_events"] = upcoming_events_at_resource(request.user, resource)
    return render(request, "resources/resource_detail.html", context)


def building_detail(request, pk):
    """A building's page: what it is, its hours, the resources inside, and
    its tips. Buildings take tips from Phase 10 on (master plan §11
    override of "not tipped or rated"); rating is still not supported."""
    building = get_object_or_404(Building, pk=pk)
    return _render_building(request, building, TipForm(building=building))


def resource_detail(request, pk):
    """A resource's page: categories, where it is, hours, description, the
    tip form, and its 10 newest active tips (type badge, optional text,
    relative time, vote counts, no author — tips are anonymous).
    """
    resource = get_object_or_404(
        Resource.objects.select_related("building").prefetch_related("categories"), pk=pk
    )
    return _render_resource(request, resource, TipForm())


def _create_tip_from_form(request, form, **target):
    """Shared by both submit views. Returns True once the tip exists;
    otherwise the reason is on ``form`` as an error."""
    if not form.is_valid():
        return False
    data = form.cleaned_data
    try:
        create_tip(
            user=request.user,
            tip_type=data["tip_type"],
            availability_signal=data["availability_signal"],
            text=data["text"],
            expiry_preset=data["expiry"],
            **target,
        )
    except ValidationError as error:
        form.add_error(None, error)
        return False
    messages.success(request, "Thanks — your tip was added.")
    return True


@login_required
@require_POST
def submit_tip(request, pk):
    """Records a ``Tip`` from the inline form on a resource's page.

    There's no separate "new tip" page — the form lives on
    ``resource_detail.html`` and posts here — so a failed submission
    re-renders that same template with the bound form's errors rather
    than redirecting to one.
    """
    resource = get_object_or_404(Resource, pk=pk)
    form = TipForm(request.POST)
    if _create_tip_from_form(request, form, resource=resource):
        return redirect("resource_detail", pk=resource.pk)
    return _render_resource(request, resource, form)


@login_required
@require_POST
def submit_building_tip(request, pk):
    """Records a ``Tip`` from the building page's form: about the building,
    and optionally one resource inside it as well."""
    building = get_object_or_404(Building, pk=pk)
    form = TipForm(request.POST, building=building)
    target = {"building": building}
    if form.is_valid() and form.cleaned_data.get("resource"):
        target["resource"] = form.cleaned_data["resource"]
    if _create_tip_from_form(request, form, **target):
        return redirect("building_detail", pk=building.pk)
    return _render_building(request, building, form)


@login_required
@require_POST
def tip_vote(request, pk):
    """Confirm or Resolved on one tip, from either detail page's tip list.

    Group A's ``cast_vote`` does the work (one vote per user, the
    resolution rule, the confirm extension); this only reports its
    rejections (already resolved, expired) as an error message and goes
    back to the page the vote came from.
    """
    tip = get_object_or_404(Tip, pk=pk)
    try:
        cast_vote(user=request.user, tip=tip, kind=request.POST.get("kind", ""))
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))

    next_url = request.POST.get("next", "")
    if url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return redirect(next_url)
    if tip.resource_id:
        return redirect("resource_detail", pk=tip.resource_id)
    return redirect("building_detail", pk=tip.building_id)


@login_required
@require_POST
def favorite_toggle(request):
    """Stars or unstars a building, resource or parking facility.

    Posted from the detail pages (a plain form, works without JS) and from
    the map's popups/panels (a JS fetch call) — the map.js caller sends
    ``Accept: application/json`` and gets ``{"favorited": bool}`` back
    instead of a redirect (07-pwa-and-phase6-plan.md B-5B task 3). Parking
    favouriting was held back by plan decision Q12 until A-3 shipped after
    the midterm; both are now true, so it's wired here the same as the
    other two target types — only the Saved page's parking section is
    still a separate, not-yet-built UI piece. The redirect target is
    validated the same way ``_safe_notification_link`` validates a
    notification's link: never an off-site or scheme-relative URL.
    """
    target_type = request.POST.get("target_type")
    try:
        target_id = int(request.POST.get("target_id", ""))
    except ValueError as error:
        raise Http404 from error

    try:
        is_favorited = toggle_favorite(request.user, target_type, target_id)
    except ValidationError as error:
        raise Http404 from error

    if "application/json" in request.headers.get("Accept", ""):
        return JsonResponse({"favorited": is_favorited})

    next_url = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        next_url = "/"
    return redirect(next_url)


def _safe_notification_link(url):
    """Only a same-site path is ever rendered as a link — never a
    ``javascript:`` URI and never a scheme-relative ``//host`` (which
    browsers resolve to a different origin, same risk as an absolute URL to
    somewhere else)."""
    return url if url.startswith("/") and not url.startswith("//") else ""


@require_safe
@login_required
def notifications_view(request):
    """The bell's page: the signed-in user's notifications, newest first,
    20 per page, older ones reachable via ``?before=<id>`` (Phase 5 Task 9,
    docs/pipeline/group-b/05-06-plan.md Phase 5C).

    Opening this page (GET, not HEAD — a safe-method request shouldn't
    have a side effect) resets ``NotificationState.notifications_seen_at``
    to now, clearing the bell's unread badge (feature/notification-badge;
    ``notification_extras.unread_notification_count`` reads it). This
    page lists the user's Updates (``notifications.updates_for``: every
    notification except tips, Phase 11 task 7) regardless of read state —
    only the badge count changes.

    "Load older" is a plain link rather than that plan's auto-loading
    ``IntersectionObserver``, which isn't built yet: a smaller, fully
    correct page now (same ordering/pagination/link-safety rules, works
    identically with JS on or off) rather than a half-built scroll
    enhancement.
    """
    if request.method == "GET":
        NotificationState.objects.update_or_create(
            user=request.user, defaults={"notifications_seen_at": timezone.now()}
        )
    notifications = updates_for(request.user).order_by("-created_at", "-id")
    before = request.GET.get("before")
    if before and before.isdigit():
        # A composite (created_at, id) cursor, matching the -created_at, -id
        # ordering exactly — not just id__lt=before, which silently breaks
        # the moment id order and created_at order disagree even slightly
        # (a backfilled/corrected timestamp, two rows written out of id
        # order in the same transaction, etc.).
        cursor = notifications.filter(pk=before).values("created_at", "id").first()
        if cursor:
            notifications = notifications.filter(
                Q(created_at__lt=cursor["created_at"])
                | Q(created_at=cursor["created_at"], id__lt=cursor["id"])
            )
    page = list(notifications[:NOTIFICATION_PAGE_SIZE])
    has_more = notifications[NOTIFICATION_PAGE_SIZE : NOTIFICATION_PAGE_SIZE + 1].exists()
    rows = [{"notification": n, "link": _safe_notification_link(n.link_url)} for n in page]
    return render(
        request,
        "resources/notifications.html",
        {"rows": rows, "has_more": has_more, "next_before": page[-1].id if page else None},
    )

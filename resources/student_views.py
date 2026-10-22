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
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST, require_safe

from . import notification_display, profile_display
from .access import access_now
from .access_display import access_display
from .accounts import account_for
from .club_pages import can_see_members
from .directions import directions_for, prefers_apple_maps
from .events import (
    SESSION_REMINDER_LEAD_MINUTES,
    session_counts_for_building,
    studying_friends_at_building,
    upcoming_events_at_resource,
)
from .favorites import favorite_ids, toggle_favorite
from .models import (
    Building,
    Club,
    ClubMembership,
    Favorite,
    NotificationState,
    Resource,
    Tip,
    UserAccount,
)
from .notifications import updates_for
from .rate_limit import SUBMISSION_CAP, collect_submission_times
from .saved_display import saved_cards
from .student_forms import ProfileIntroForm, TipForm
from .tip_display import tips_for_page
from .tips import cast_vote, create_tip

NOTIFICATION_PAGE_SIZE = 20


SAVED_TYPES = ("all", "building", "resource", "parking")
SAVED_SORTS = ("saved", "name")
SAVED_TYPE_LABELS = {"building": "buildings", "resource": "resources", "parking": "parking"}


def saved_view(request):
    """The Saved tab: a signed-in student's saved buildings, resources and
    parking as cards with live status and the newest tip (Phase 19f A).

    Not login-protected: it is a nav tab, so an anonymous visitor sees a
    sign-in prompt instead of being redirected away, same as the Profile
    tab. ``?type=`` filters (``all|building|resource|parking``; anything
    else is ``all``) and ``?sort=`` orders (``saved``, newest-saved first as
    ``favorites_for`` returns them, or ``name``, A-Z ignoring case). Card
    shaping is ``saved_display.saved_cards``. Parking is included now (plan
    J-7): the Q12 hold ended, see ``favorite_toggle``.

    The ``buildings`` and ``resources`` context keys from Phase 5B stay, so
    nothing that reads them breaks.
    """
    if not request.user.is_authenticated:
        return render(request, "resources/saved.html")
    selected_type = request.GET.get("type", "all")
    if selected_type not in SAVED_TYPES:
        selected_type = "all"
    selected_sort = request.GET.get("sort", "saved")
    if selected_sort not in SAVED_SORTS:
        selected_sort = "saved"

    saved = saved_cards(request.user, at=timezone.now())
    cards = saved["cards"]
    if selected_type != "all":
        cards = [card for card in cards if card["kind"] == selected_type]
    if selected_sort == "name":
        cards = sorted(cards, key=lambda card: card["name"].casefold())
    map_points = [
        {
            "name": card["name"],
            "url": card["url"],
            "lat": card["lat"],
            "lng": card["lng"],
            "kind": card["kind"],
        }
        for card in cards
        if card["lat"] is not None and card["lng"] is not None
    ]
    by_kind = {
        kind: [card["obj"] for card in saved["cards"] if card["kind"] == kind]
        for kind in (Favorite.TargetType.BUILDING, Favorite.TargetType.RESOURCE)
    }
    return render(
        request,
        "resources/saved.html",
        {
            "cards": cards,
            "counts": saved["counts"],
            "selected_type": selected_type,
            "selected_type_label": SAVED_TYPE_LABELS.get(selected_type, ""),
            "selected_sort": selected_sort,
            "map_points": map_points,
            "buildings": by_kind[Favorite.TargetType.BUILDING],
            "resources": by_kind[Favorite.TargetType.RESOURCE],
        },
    )


def _profile_context(request, intro_form=None):
    """Everything the signed-in Profile shows. ``intro_form`` is a bound
    ``ProfileIntroForm`` with errors when ``profile_intro`` re-renders;
    otherwise an unbound one for the user's ``UserAccount``.

    19f D's rule that a GET never creates a ``UserAccount`` was superseded
    by 19h-1 (plan Phase 6 task 9): ``accounts.account_for`` creates the row,
    with its Campus Compass ID, the first time a signed-in user opens the
    Profile. It is one insert per user, ever (plan R-6)."""
    user = request.user
    now = timezone.now()
    memberships = (
        ClubMembership.objects.filter(user=user, club__in=Club.objects.visible())
        .select_related("club", "role")
        .order_by("club__name")
    )
    # Which clubs get a "Manage" link: Group D's permission rule, via club_pages.
    manage_link_club_ids = {m.club_id for m in memberships if can_see_members(user, m.club)}
    registered_clubs = Club.objects.filter(submitted_by=user).order_by("name")
    # Phase 19h-1: every signed-in Profile view makes sure the account has a
    # Campus Compass ID (seeded and admin-made accounts get theirs here, once).
    # An invalid intro post re-renders without creating anything (19f D).
    if intro_form is None:
        account = account_for(user)
        intro_form = ProfileIntroForm(instance=account)
    else:
        account = UserAccount.objects.filter(user=user).first()
    return {
        "memberships": memberships,
        "manage_link_club_ids": manage_link_club_ids,
        "registered_clubs": registered_clubs,
        "submissions_used": len(collect_submission_times(user)),
        "submission_cap": SUBMISSION_CAP,
        "account": account,
        "initials": profile_display.initials(user),
        "avatar_color": account.avatar_color if account else UserAccount.AvatarColor.GREEN,
        "campus_id": account.campus_id if account else None,
        "avatar_colors": UserAccount.AvatarColor.choices,
        "intro_form": intro_form,
        "my_events": profile_display.my_events(user, now=now),
        "stats": profile_display.stats(user, now=now),
        "reminder_lead_minutes": SESSION_REMINDER_LEAD_MINUTES,
    }


def profile(request):
    """The Profile tab: sign in when signed out; account, submissions, clubs
    and events when signed in (Phase 5A, redesigned in Phase 19f D).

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
    get a "Manage" link to the club page's Manage section. There is no
    "Signed in as" line and no "Club officer" tag (P19 19f D).
    """
    if not request.user.is_authenticated:
        return render(request, "resources/profile.html")
    return render(request, "resources/profile.html", _profile_context(request))


@login_required
@require_POST
def profile_intro(request):
    """Saves the Profile's "Photo and intro" form (Phase 19f D).

    The form is validated against an unsaved ``UserAccount`` first, so an
    invalid post (a 161-character intro, an unknown colour) re-renders the
    Profile with the errors and changes no row. Only a valid post fetches or
    creates the user's row (``accounts.account_for``, which also gives a new
    row its Campus Compass ID) and saves the two fields.
    """
    existing = UserAccount.objects.filter(user=request.user).first()
    form = ProfileIntroForm(request.POST, instance=existing or UserAccount(user=request.user))
    if not form.is_valid():
        return render(request, "resources/profile.html", _profile_context(request, intro_form=form))
    account = account_for(request.user)
    account.bio = form.cleaned_data["bio"]
    account.avatar_color = form.cleaned_data["avatar_color"]
    account.save(update_fields=["bio", "avatar_color"])
    messages.success(request, "Intro saved.")
    return redirect(reverse("profile") + "#intro")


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


def _parse_since(value, now):
    """The ``since`` cursor of the Notifications page: an aware ISO 8601
    datetime no later than ``now``, or None for anything else (missing,
    garbage, naive or in the future), so a hand-edited URL can never mark
    the future as "already seen"."""
    if not value:
        return None
    try:
        parsed = parse_datetime(value)
    except ValueError:
        return None
    if parsed is None or timezone.is_naive(parsed) or parsed > now:
        return None
    return parsed


def _cursor_filter(queryset, before):
    """Rows of ``queryset`` strictly after the ``before`` row (an id) in its
    ``-created_at, -id`` order. A composite ``(created_at, id)`` cursor, not
    just ``id__lt=before``, which silently breaks the moment id order and
    created_at order disagree even slightly (a backfilled timestamp, two
    rows written out of id order in one transaction, etc.)."""
    if not (before and before.isdigit()):
        return queryset
    cursor = queryset.filter(pk=before).values("created_at", "id").first()
    if not cursor:
        return queryset
    return queryset.filter(
        Q(created_at__lt=cursor["created_at"])
        | Q(created_at=cursor["created_at"], id__lt=cursor["id"])
    )


@require_safe
@login_required
def notifications_view(request):
    """The bell's page: the signed-in user's notifications, newest first,
    20 per page, older ones reachable via ``?before=<id>`` (Phase 5 Task 9,
    docs/pipeline/group-b/05-06-plan.md Phase 5C), with the Phase 19f C rail.

    Opening this page (GET, not HEAD — a safe-method request shouldn't
    have a side effect) resets ``NotificationState.notifications_seen_at``
    to now, clearing the bell's unread badge (feature/notification-badge;
    ``notification_extras.unread_notification_count`` reads it). That
    contract is unchanged by the rail (plan J-16): the value read *before*
    the reset is what tints this visit's unread rows, and the rail links,
    "Load older" and "Mark all as read" carry it on as ``?since=`` so the
    tint survives filter clicks within one visit.

    ``?kind=`` is ``all`` (default), ``events``, ``clubs``, ``study`` or
    ``tips`` (``notification_display``). The first four list Updates
    (``notifications.updates_for``: every notification except tips, Phase 11
    task 7). ``tips`` lists active tips on the student's saved places
    instead, paged the same way; those are counted in the rail only and
    never added to the bell.

    "Load older" is a plain link rather than that plan's auto-loading
    ``IntersectionObserver``: a smaller, fully correct page (same ordering,
    pagination and link-safety rules, works identically with JS on or off).
    """
    now = timezone.now()
    previous_seen_at = (
        NotificationState.objects.filter(user=request.user)
        .values_list("notifications_seen_at", flat=True)
        .first()
    )
    if request.method == "GET":
        NotificationState.objects.update_or_create(
            user=request.user, defaults={"notifications_seen_at": now}
        )
    cutoff = _parse_since(request.GET.get("since"), now) or previous_seen_at
    kind = request.GET.get("kind", "all")
    if kind not in notification_display.RAIL_KINDS:
        kind = "all"
    before = request.GET.get("before")
    today = timezone.localdate(now)

    tips = notification_display.saved_place_tips(request.user, now=now)
    if kind == "tips":
        page_source = _cursor_filter(tips, before)
        page = list(page_source[:NOTIFICATION_PAGE_SIZE])
        has_more = page_source[NOTIFICATION_PAGE_SIZE : NOTIFICATION_PAGE_SIZE + 1].exists()
        rows = []
        for tip in page:
            if tip.resource_id:
                place, url = tip.resource.name, reverse("resource_detail", args=[tip.resource_id])
            else:
                place, url = tip.building.name, reverse("building_detail", args=[tip.building_id])
            rows.append(
                {
                    "tip": tip,
                    "place_name": place,
                    "place_url": url,
                    "unread": cutoff is None or tip.created_at > cutoff,
                    "day": "today" if timezone.localdate(tip.created_at) == today else "earlier",
                }
            )
    else:
        updates = notification_display.filter_kind(updates_for(request.user), kind)
        updates = _cursor_filter(updates.order_by("-created_at", "-id"), before)
        page = list(updates[:NOTIFICATION_PAGE_SIZE])
        has_more = updates[NOTIFICATION_PAGE_SIZE : NOTIFICATION_PAGE_SIZE + 1].exists()
        rows = []
        for notification in page:
            row_kind = notification_display.kind_of(notification.type)
            spec = notification_display.NOTIFICATION_KINDS.get(row_kind, {})
            rows.append(
                {
                    "notification": notification,
                    "link": _safe_notification_link(notification.link_url),
                    "unread": cutoff is None or notification.created_at > cutoff,
                    "kind": row_kind,
                    "tone": spec.get("tone", notification_display.DEFAULT_TONE),
                    "link_label": spec.get("link_label", notification_display.DEFAULT_LINK_LABEL),
                    "day": (
                        "today"
                        if timezone.localdate(notification.created_at) == today
                        else "earlier"
                    ),
                }
            )

    counts = notification_display.unread_counts(request.user, cutoff)
    tips_new = (tips.filter(created_at__gt=cutoff) if cutoff else tips).count()
    return render(
        request,
        "resources/notifications.html",
        {
            "rows": rows,
            "today_rows": [row for row in rows if row["day"] == "today"],
            "earlier_rows": [row for row in rows if row["day"] == "earlier"],
            "has_more": has_more,
            "next_before": page[-1].id if page else None,
            "kind": kind,
            "counts": counts,
            "tips_new": tips_new,
            "tips_preview": list(tips[:3]) if kind != "tips" else [],
            "has_saved_places": notification_display.has_saved_places(request.user),
            "since_param": cutoff.isoformat() if cutoff else "",
            "any_unread": counts["all"] > 0,
        },
    )


@login_required
@require_POST
def notifications_mark_read(request):
    """ "Mark all as read" on the Notifications page (Phase 19f C): sets
    ``notifications_seen_at`` to now and returns to the same rail kind with
    no ``since``, so every row renders read. It writes only the read state
    the bell already uses; no message is added."""
    NotificationState.objects.update_or_create(
        user=request.user, defaults={"notifications_seen_at": timezone.now()}
    )
    kind = request.POST.get("kind", "all")
    if kind not in notification_display.RAIL_KINDS:
        kind = "all"
    return redirect(f"{reverse('notifications')}?kind={kind}")

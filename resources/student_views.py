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
free-text ``hours`` field only.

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

from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST, require_safe

from . import activity, my_clubs, report_issues, saved_cards
from .accounts import profile_for
from .building_page import build_building_page
from .club_pages import can_see_members
from .directions import directions_for, prefers_apple_maps
from .email_gate import confirmed_email_required
from .events import (
    session_counts_for_building,
    studying_friends_at_building,
    upcoming_events_at_resource,
)
from .favorites import favorite_ids, favorites_for, toggle_favorite
from .forms import ProfileDetailsForm
from .list_search import clean_query, matches, words_filter
from .models import (
    PROFILE_BIO_MAX,
    Building,
    Club,
    Event,
    EventRegistration,
    Favorite,
    NotificationState,
    Resource,
    Tip,
    TipVote,
)
from .notifications import (
    category_of,
    raw_types_for,
    safe_notification_link,
    update_counts,
    updates_for,
)
from .rate_limit import SUBMISSION_CAP, collect_submission_times
from .request_ids import positive_int
from .resource_page import build_resource_page
from .room_rules import DEMO_RESERVATION_LABEL
from .rooms import my_study_rooms
from .student_forms import TipForm
from .tip_display import SAVED_TIPS_SHOWN, TIPS_SHOWN, tips_for_page, tips_on_saved_places
from .tips import CLEAR_VOTE, cast_vote, create_tip

NOTIFICATION_PAGE_SIZE = 20
# How many upcoming registered events the Profile page lists before "See all".
PROFILE_ROOMS_SHOWN = 3
PROFILE_EVENTS_SHOWN = 3


def saved_view(request):
    """The Saved tab: a signed-in student's favourited buildings and resources as cards
    (Phase 19f, ``saved_cards``), newest-saved-first or by name (``?sort=recent|name``),
    narrowed with ``?type=buildings|resources``. Both are plain GET links, no JavaScript.

    Not login-protected: it is a nav tab, so an anonymous visitor sees a
    sign-in prompt instead of being redirected away, same as the Profile
    tab. Parking is left off this page on purpose (plan Q12 hold) even
    though ``toggle_favorite`` and the ``Favorite`` model both support it.
    """
    if not request.user.is_authenticated:
        return render(request, "resources/saved.html")
    favorites = favorites_for(request.user)
    every_card = saved_cards.build_cards(favorites)
    type_filter = saved_cards.clean_type(request.GET.get("type"))
    sort = saved_cards.clean_sort(request.GET.get("sort"))
    # ?q= narrows by place name, the building it is in and its newest tip; the chip counts follow it.
    query = clean_query(request.GET.get("q"))
    found = [
        card
        for card in every_card
        if matches(query, card["name"], card["subtitle"], (card["tip"] or {}).get("text"))
    ]
    cards = saved_cards.filter_and_sort(found, type_filter=type_filter, sort=sort)
    return render(
        request,
        "resources/saved.html",
        {
            "cards": cards,
            "total": len(every_card),
            "found": len(found),
            "building_count": sum(1 for c in found if c["kind"] == "building"),
            "resource_count": sum(1 for c in found if c["kind"] == "resource"),
            "query": query,
            "type_filter": type_filter,
            "sort": sort,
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
    # Phase 19i: the first PROFILE_CLUBS_SHOWN memberships (pending requests first, then by role,
    # then by name), with "View all (N)" for the rest. Only the clubs shown are asked about
    # "Manage", so the query count stays the same however many clubs the student is in.
    everything = my_clubs.membership_queryset(user)
    membership_total = everything.count()
    memberships = my_clubs.decorate(everything[: my_clubs.PROFILE_CLUBS_SHOWN])
    # Which clubs get a "Manage" link: Group D's permission rule, via club_pages.
    manage_link_club_ids = {m.club_id for m in memberships if can_see_members(user, m.club)}
    upcoming_events = list(
        EventRegistration.objects.filter(
            user=user,
            status=EventRegistration.Status.REGISTERED,
            event__end_time__gte=timezone.now(),
            event__status=Event.Status.ACTIVE,
        )
        .select_related("event", "event__club")
        .order_by("event__start_time", "pk")[:PROFILE_EVENTS_SHOWN]
    )
    registered_clubs = Club.objects.filter(submitted_by=user).order_by("name")
    details = profile_for(user)
    return render(
        request,
        "resources/profile.html",
        {
            "bio": details.bio,
            "avatar_color": details.avatar_color,
            "campus_id": details.campus_id,
            "initials": _initials(user),
            "memberships": memberships,
            "membership_total": membership_total,
            "view_all_clubs": membership_total > my_clubs.PROFILE_CLUBS_SHOWN,
            "upcoming_events": upcoming_events,
            "my_study_rooms": my_study_rooms(user)[:PROFILE_ROOMS_SHOWN],
            "demo_label": DEMO_RESERVATION_LABEL,
            "manage_link_club_ids": manage_link_club_ids,
            "registered_clubs": registered_clubs,
            "submissions_used": len(collect_submission_times(user)),
            "submission_cap": SUBMISSION_CAP,
        },
    )


@require_safe
@login_required
def my_clubs_page(request):
    """ "My clubs": every club the signed-in student belongs to or has asked to join, as the same
    cards Browse clubs uses, each with its role line and status pill, 12 to a page (Phase 19i).
    Read-only; one query for the page, one for the count, however many memberships there are."""
    selected = my_clubs.clean_filter(request.GET.get("filter"))
    search = clean_query(request.GET.get("q"))
    counts = my_clubs.filter_counts(request.user, search)
    # With a search, "total" is still every club they are in, so "no matches" and "no clubs" differ.
    total = my_clubs.filter_counts(request.user)["all"] if search else counts["all"]
    found = my_clubs.membership_queryset(request.user).filter(words_filter(search, "club__name"))
    page = Paginator(my_clubs.apply_filter(found, selected), my_clubs.MY_CLUBS_PER_PAGE)
    page_obj = page.get_page(request.GET.get("page"))
    memberships = my_clubs.decorate(page_obj.object_list)

    def url(page_number=None, *, filter_name=selected):
        params = {"filter": filter_name, "q": search, "page": page_number}
        query = urlencode({key: value for key, value in params.items() if value})
        return f"?{query}" if query else reverse("my_clubs")

    chips = [
        {
            "label": label,
            "count": counts[key],
            "url": url(filter_name=name),
            "current": name == selected,
        }
        for key, name, label in (
            ("all", "", "All"),
            ("lead", "lead", "I lead"),
            ("member", "member", "Member"),
            ("pending", "pending", "Pending"),
        )
    ]
    return render(
        request,
        "resources/my_clubs.html",
        {
            "cards": my_clubs.my_club_cards(request.user, memberships),
            "page_obj": page_obj,
            "total": total,
            "query": search,
            "chips": chips,
            "filter": selected,
            "prev_url": url(page_obj.previous_page_number()) if page_obj.has_previous() else "",
            "next_url": url(page_obj.next_page_number()) if page_obj.has_next() else "",
        },
    )


def _initials(user):
    """Up to two capital letters for the avatar: first and last name when the account has them,
    else the first two characters of the username."""
    first, last = (user.first_name or "").strip(), (user.last_name or "").strip()
    if first and last:
        return (first[0] + last[0]).upper()
    return (first or last or user.username)[:2].upper()


@login_required
def profile_edit(request):
    """ "Edit intro": the optional bio and the initials-avatar color (Phase 19f). Saves to
    ``ProfileDetails``, created on first save (see that model for why it is not StudentProfile)."""
    details = profile_for(request.user)
    if request.method == "POST":
        form = ProfileDetailsForm(request.POST, instance=details)
        if form.is_valid():
            form.save()
            messages.success(request, "Your intro is saved.")
            return redirect("profile")
    else:
        form = ProfileDetailsForm(instance=details)
    return render(
        request,
        "resources/profile_edit.html",
        {
            "form": form,
            "initials": _initials(request.user),
            "bio_max": PROFILE_BIO_MAX,
            # Read-only, for the card's header (Phase 20l).
            "display_name": request.user.get_full_name() or request.user.username,
            "campus_id": details.campus_id,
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
        "tips": tips_for_page(
            tips,
            tip_type=selected_type or None,
            viewer=request.user if request.user.is_authenticated else None,
        ),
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


def _issues_context(viewer, target_type, target_id):
    """The Known issues card and the header chip's count of unfixed ones."""
    issues = report_issues.known_issues(target_type, target_id, viewer=viewer)
    return {"issues": issues, "open_issues": report_issues.open_count(issues)}


def _render_building(request, building, tip_form, room_form_state=None):
    """The building page. Its "Access" block (Phase 13) comes from ``building_access``, the same
    function the resource page uses, so the two always agree.

    ``room_form_state`` is set by ``room_views.room_book`` when a booking was refused: the page is
    drawn on its Study rooms tab with the refusal beside the room it came from."""
    resources = building.resources.prefetch_related("categories").order_by("name")
    is_favorited = False
    if request.user.is_authenticated:
        is_favorited = building.pk in favorite_ids(request.user)[Favorite.TargetType.BUILDING]
    context = {
        "building": building,
        "resources": resources,
        "is_favorited": is_favorited,
        "session_counts": session_counts_for_building(building),
        # One row per friend: a friend in two sessions at once is still one person here.
        "studying_friends": list(
            {
                row.user_id: row for row in studying_friends_at_building(request.user, building)
            }.values()
        ),
        "access_source_url": building.access_source_url,
    }
    context.update(_directions_context(request, building))
    context.update(_tip_context(request, building.tips.all(), tip_form))
    # The banner and the tip count look at every active tip, not just the ?type= filtered list.
    active_tips = (
        tips_for_page(building.tips.all()) if context["selected_tip_type"] else context["tips"]
    )
    context.update(
        build_building_page(
            building,
            user=request.user,
            tab="rooms" if room_form_state else request.GET.get("tab"),
            active_tips=active_tips,
            tip_cap=TIPS_SHOWN,
            day_raw=room_form_state["day"] if room_form_state else request.GET.get("day", ""),
            room_form_state=room_form_state,
            move_id=(room_form_state or {}).get("move") or request.GET.get("move"),
        )
    )
    context.update(_issues_context(request.user, "building", building.pk))
    return render(request, "resources/building_detail.html", context)


def _render_resource(request, resource, tip_form):
    is_favorited = False
    if request.user.is_authenticated:
        is_favorited = resource.pk in favorite_ids(request.user)[Favorite.TargetType.RESOURCE]
    context = {"resource": resource, "is_favorited": is_favorited}
    context.update(_directions_context(request, resource))
    context.update(_tip_context(request, resource.tip_set.all(), tip_form))
    context["upcoming_events"] = upcoming_events_at_resource(request.user, resource)
    # The availability banner and the tip count look at every active tip, not just
    # the ones the ?type= filter leaves in the list.
    active_tips = (
        tips_for_page(resource.tip_set.all()) if context["selected_tip_type"] else context["tips"]
    )
    context.update(
        build_resource_page(
            resource,
            tab=request.GET.get("tab"),
            active_tips=active_tips,
            upcoming_events=context["upcoming_events"],
            tip_cap=TIPS_SHOWN,
        )
    )
    context.update(_issues_context(request.user, "resource", resource.pk))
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
@confirmed_email_required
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
@confirmed_email_required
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


def _tip_vote_state(tip):
    """The tip's current counts and status, for the JSON reply to a vote."""
    tip.refresh_from_db()
    votes = TipVote.objects.filter(tip=tip)
    return {
        "confirm_count": votes.filter(kind=TipVote.Kind.CONFIRM).count(),
        "resolved_count": votes.filter(kind=TipVote.Kind.RESOLVED).count(),
        "status": tip.status,
    }


@login_required
@require_POST
def tip_vote(request, pk):
    """Confirm or Resolved on one tip, from either detail page's tip list or the map panel.

    Group A's ``cast_vote`` does the work (one vote per user, the resolution rule, the confirm
    extension); this only reports its rejections (already resolved, expired). A normal form post
    gets the rejection as an error message and goes back to the page the vote came from. The map
    panel's fetch sends ``Accept: application/json`` (the ``favorite_toggle`` pattern) and gets
    ``{"ok": true, "confirm_count", "resolved_count", "status", "my_vote"}``, or
    ``{"ok": false, "error", ...}`` with status 400 for a rejected vote, instead of a redirect.
    """
    tip = get_object_or_404(Tip, pk=pk)
    wants_json = "application/json" in request.headers.get("Accept", "")
    kind = request.POST.get("kind", "")
    try:
        cast_vote(user=request.user, tip=tip, kind=kind)
    except ValidationError as error:
        if wants_json:
            return JsonResponse(
                {"ok": False, "error": " ".join(error.messages), **_tip_vote_state(tip)},
                status=400,
            )
        messages.error(request, " ".join(error.messages))
    else:
        if wants_json:
            my_vote = None if kind == CLEAR_VOTE else kind
            return JsonResponse({"ok": True, **_tip_vote_state(tip), "my_vote": my_vote})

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
    target_id = positive_int(request.POST.get("target_id"))
    if target_id is None:
        raise Http404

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
    """Only a same-site path is ever rendered as a link; see
    ``notifications.safe_notification_link`` (the one rule, shared with the live summary)."""
    return safe_notification_link(url)


NOTIFICATION_FILTERS = ("all", "events", "clubs", "study", "tips")


def _notification_filter(value):
    """``?filter=`` as one of NOTIFICATION_FILTERS; anything else is "all"."""
    return value if value in NOTIFICATION_FILTERS else "all"


@require_safe
@login_required
def notifications_view(request):
    """The bell's page: the signed-in user's Updates, newest first, 20 per page, older ones
    reachable via ``?before=<id>`` (Phase 5 Task 9), with a left rail of filters (Phase 19f):
    All, Events, Clubs, Study groups (``?filter=``) and Tips, each with a count.

    Opening this page (GET, not HEAD — a safe-method request shouldn't have a side effect)
    resets ``NotificationState.notifications_seen_at`` to now, clearing the bell's unread
    badge, exactly as before. The value it had *before* that reset decides which rows show as
    new (tinted, with a dot) on this visit, so the page can say what arrived since the last
    one; there is no per-row read state. This page lists the user's Updates
    (``notifications.updates_for``: every notification except tips, Phase 11 task 7), so tips
    never appear under All and never count toward the bell. The Tips filter is a separate list:
    the active tips on the places the user saved (``tip_display.tips_on_saved_places``).

    "Load older" is a plain link rather than an auto-loading scroll: a fully correct page that
    works identically with JS on or off. Marking everything read is a POST to its own route
    (``notifications_mark_read``); this view stays read-only apart from the seen-at reset.
    """
    state = NotificationState.objects.filter(user=request.user).first()
    seen_before = state.notifications_seen_at if state else None
    if request.method == "GET":
        NotificationState.objects.update_or_create(
            user=request.user, defaults={"notifications_seen_at": timezone.now()}
        )
    active = _notification_filter(request.GET.get("filter"))
    query = clean_query(request.GET.get("q"))
    counts = update_counts(request.user, seen_before)
    tips_total, tip_rows = tips_on_saved_places(
        request.user, limit=SAVED_TIPS_SHOWN if active == "tips" else 0
    )

    # One row per event the viewer hosts or officiates (task 13), on All, Events and Study groups.
    groups = []
    if active in ("all", "events", "study"):
        groups = activity.groups_for(request.user, query=query, scope=active)
    has_groups = bool(groups) or (
        bool(query) and bool(activity.groups_for(request.user, scope=active))
    )

    rows, has_more, next_before = [], False, None
    if active != "tips":
        notifications = updates_for(request.user).order_by("-created_at", "-id")
        if active != "all":
            notifications = notifications.filter(type__in=raw_types_for(request.user, active))
        # ?q= keeps messages with every word in them: the event, club or person is named in the text.
        notifications = notifications.filter(words_filter(query, "message"))
        before = positive_int(request.GET.get("before"))
        if before:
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
        today = timezone.localdate()
        rows = [
            {
                "notification": n,
                "link": _safe_notification_link(n.link_url),
                "category": category_of(n.type),
                "is_new": seen_before is None or n.created_at > seen_before,
                "group": "Today" if timezone.localtime(n.created_at).date() == today else "Earlier",
            }
            for n in page
        ]
        next_before = page[-1].id if page else None

    rail = [
        {"key": "all", "label": "All", "count": counts["all"][1], "new_label": True},
        {"key": "events", "label": "Events", "count": counts["events"][1]},
        {"key": "clubs", "label": "Clubs", "count": counts["clubs"][1]},
        {"key": "study", "label": "Study groups", "count": counts["study"][1]},
        {"key": "tips", "label": "Tips", "count": tips_total},
    ]
    return render(
        request,
        "resources/notifications.html",
        {
            "rows": rows,
            "has_more": has_more,
            "next_before": next_before,
            "filter": active,
            "filter_label": next(item["label"] for item in rail if item["key"] == active),
            "rail": rail,
            "tips": tip_rows,
            "tips_total": tips_total,
            "has_updates": counts["all"][0] > 0 or has_groups,
            "groups": groups,
            "query": query,
        },
    )


@require_POST
@login_required
def notifications_mark_read(request):
    """ "Mark all as read": the same reset opening the page does, as an explicit POST, then back
    to the page (and the filter it was on)."""
    NotificationState.objects.update_or_create(
        user=request.user, defaults={"notifications_seen_at": timezone.now()}
    )
    activity.mark_all_read(request.user)  # and every activity group, each with its own read time
    active = _notification_filter(request.POST.get("filter"))
    target = reverse("notifications")
    return redirect(f"{target}?filter={active}" if active != "all" else target)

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

Phase 5 shells (owner decision, 2026-09-30, kept on 2026-10-05): the
``Tip``, ``Favorite`` and ``Notification`` models exist, but Group A hasn't
built its tip and favourite helpers yet, so submitting a tip, favouriting
something and the Saved sections stay disabled or empty placeholders.
Nothing here writes data. ``resource_detail`` reads the most recent tip
from the last ``ranking.RECENT_TIP_WINDOW`` (display doesn't need a write
helper), and ``notifications_list`` reads the signed-in user's own rows
that Group A's ``notify()`` wrote.

The Events tab is a Phase 7A shell: Group A's ``Event`` model doesn't exist
yet, so ``events_placeholder`` lays out the chips, search and sort with an
empty state (docs/pipeline/group-b/10-phase7-plan.md, Phase 7A task 5).
"""

from urllib.parse import urlencode

from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_safe

from .club_pages import can_see_members
from .models import Building, Club, ClubMembership, Notification, Resource
from .ranking import recent_tip_cutoff
from .rate_limit import SUBMISSION_CAP, collect_submission_times

# Events tab controls (Phase 7A shell). The first entry of each is the default.
# Newest day first is the master plan's wording (owner decision, 2026-10-05).
EVENT_SHOW_CHOICES = (("all", "All"), ("mine", "My clubs"), ("week", "This week"))
EVENT_ORDER_CHOICES = (("latest", "Newest first"), ("soonest", "Soonest first"))
EVENT_SEARCH_MAX_LENGTH = 100


def _choice(value, choices):
    """``value`` if it is one of ``choices``' keys, else the first key."""
    keys = [key for key, _label in choices]
    return value if value in keys else keys[0]


@require_safe
def events_placeholder(request):
    """The Events tab, a Phase 7A shell until Group A's ``Event`` model exists.

    Reads ``?show=all|mine|week``, ``?q=`` (trimmed, at most 100 characters)
    and ``?order=latest|soonest`` so the chips, search box and sort control
    have their final shape and state, then shows an empty state, because
    there are no events to list. Unknown values fall back to the defaults
    (``all``, ``latest``). In Phase 7B the same controls filter Group A's
    ``Event.objects.visible_to(user)``; nothing here filters anything yet.
    """
    show = _choice(request.GET.get("show"), EVENT_SHOW_CHOICES)
    order = _choice(request.GET.get("order"), EVENT_ORDER_CHOICES)
    q = request.GET.get("q", "").strip()[:EVENT_SEARCH_MAX_LENGTH]

    def url_for(**changes):
        params = {"show": show, "order": order, "q": q}
        params.update(changes)
        return "?" + urlencode({key: value for key, value in params.items() if value})

    chips = [
        {"label": label, "url": url_for(show=key), "current": key == show}
        for key, label in EVENT_SHOW_CHOICES
    ]
    orders = [
        {"label": label, "url": url_for(order=key), "current": key == order}
        for key, label in EVENT_ORDER_CHOICES
    ]
    return render(
        request,
        "resources/events.html",
        {
            "show": show,
            "order": order,
            "q": q,
            "chips": chips,
            "orders": orders,
            "search_max_length": EVENT_SEARCH_MAX_LENGTH,
        },
    )


def saved_placeholder(request):
    """The Saved tab until favourites arrive in Phase 5B.

    Not login-protected: it is a nav tab, so an anonymous visitor sees a
    sign-in prompt instead of being redirected away. Signed in, it shows the
    Buildings, Resources and Parking sections empty: they fill from Group
    A's ``favorites_for(user)`` once the ``Favorite`` model exists.
    """
    return render(request, "resources/saved.html")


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


def building_detail(request, pk):
    """A building's page: what it is, its hours, and the resources inside."""
    building = get_object_or_404(Building, pk=pk)
    resources = building.resources.prefetch_related("categories").order_by("name")
    return render(
        request,
        "resources/building_detail.html",
        {"building": building, "resources": resources},
    )


def resource_detail(request, pk):
    """A resource's page: categories, where it is, hours, description, and
    its most recent tip from the last ``ranking.RECENT_TIP_WINDOW``, if any
    (Tip.Meta.ordering is -created_at, so .first() is the latest). Older
    tips aren't shown, matching what Near Me counts. Submitting a tip is
    still disabled until Group A's tip helper exists; this only reads.
    """
    resource = get_object_or_404(
        Resource.objects.select_related("building").prefetch_related("categories"), pk=pk
    )
    latest_tip = resource.tip_set.filter(created_at__gte=recent_tip_cutoff()).first()
    return render(
        request,
        "resources/resource_detail.html",
        {"resource": resource, "latest_tip": latest_tip},
    )


# --- Notification bell (Phase 5 task 9) -------------------------------------

NOTIFICATIONS_PAGE_SIZE = 20

# Notification.type -> icon id from the design reference's sprite. "club" is
# what Group D's succession code sends today (a presidency nomination); the
# other keys are the vocabulary proposed to Group A (10-phase7-plan.md
# A-E12) plus the examples in the model's own comment. Anything else gets
# the plain bell.
NOTIFICATION_ICONS = {
    "club": "i-crown",
    "president_nominated": "i-crown",
    "waitlist": "i-up",
    "event_waitlist_promoted": "i-up",
    "event_cancelled": "i-calx",
    "club_joined": "i-usercheck",
}
DEFAULT_NOTIFICATION_ICON = "i-bell"


def safe_site_path(url):
    """``url`` when it is a path on this site, otherwise "".

    Only "/..." paths are linked: never another scheme or host, and never a
    protocol-relative "//host" (or "/\\host", which browsers read the same
    way). Django's ``url_has_allowed_host_and_scheme`` with no allowed hosts
    rejects anything that names a host once browser quirks (backslashes,
    stripped tabs and newlines) are applied.
    """
    url = url or ""
    if not url.startswith("/") or url.startswith("//"):
        return ""
    if not url_has_allowed_host_and_scheme(url, allowed_hosts=set()):
        return ""
    return url


@require_safe
@login_required
def notifications_list(request):
    """The bell's page: the signed-in user's own notifications, newest first.

    Rows come from Group A's ``Notification`` model (written by ``notify()``)
    ordered by ``-created_at, -id``, 20 at a time. ``?before=<id>`` returns
    the 20 rows strictly older than that row by ``(created_at, id)``; an id
    that isn't one of the viewer's own rows is a 404, so nobody can probe
    another user's list. ``?partial=1`` returns only the rows and the
    footer, which ``static/resources/notifications.js`` appends as the list
    scrolls; without JavaScript the footer's "Load older" link is a normal
    link to the next page. There is no unread count: the model has no read
    state.
    """
    rows = Notification.objects.filter(user=request.user)
    before = request.GET.get("before")
    if before is not None:
        if not before.isdigit():
            raise Http404
        anchor = get_object_or_404(rows, pk=int(before))
        rows = rows.filter(
            Q(created_at__lt=anchor.created_at) | Q(created_at=anchor.created_at, id__lt=anchor.id)
        )
    page = list(rows.order_by("-created_at", "-id")[: NOTIFICATIONS_PAGE_SIZE + 1])
    has_older = len(page) > NOTIFICATIONS_PAGE_SIZE
    page = page[:NOTIFICATIONS_PAGE_SIZE]
    for notification in page:
        notification.icon = NOTIFICATION_ICONS.get(notification.type, DEFAULT_NOTIFICATION_ICON)
        notification.safe_link = safe_site_path(notification.link_url)
    context = {
        "notifications": page,
        "older_before": page[-1].pk if has_older else None,
        "is_first_page": before is None,
    }
    if request.GET.get("partial") == "1":
        return render(request, "resources/_notification_page.html", context)
    return render(request, "resources/notifications.html", context)

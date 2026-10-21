"""Club screens for students (Group B): the clubs list, plus the helper pages
around Group D's club page.

The club page itself (``/clubs/<club_id>/``) is Group D's ``club_detail``
view in ``resources/views.py``, rendered with Group B's
``resources/club_detail.html``; its Manage section posts to Group D's
membership views. The pages here only read rows and never accept a POST
(``require_safe``: anything but GET/HEAD is a 405):

- ``club_members``: the old members page, now a redirect to the club page's
  Manage section, kept so existing links keep working.
- ``club_transfer``: GET page listing other active members. The form posts
  to Group D's ``club_transfer_submit``.
- ``club_leave_confirm``: a confirm step whose form posts to Group D's
  ``club_leave``.

Which clubs students may see is Group D's rule, so every query here starts
from ``Club.objects.visible()``, and who may see member data is decided by
Group D's ``user_has_club_permission``.
"""

from urllib.parse import urlencode

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, F, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_safe

from .club_discovery import featured_clubs
from .clubs import user_has_club_permission
from .models import Club, ClubMembership, EventRegistration

CLUBS_PER_PAGE = 12

_ACTIVE_MEMBERS = Count("memberships", filter=Q(memberships__status=ClubMembership.Status.ACTIVE))

# Active members listed by role rank (members with no role last), then username.
_MEMBER_ORDER = (F("role__rank").asc(nulls_last=True), "user__username")


def _viewer_membership(user, club):
    """The signed-in viewer's membership row on ``club`` (any status), or None."""
    if not user.is_authenticated:
        return None
    return ClubMembership.objects.filter(user=user, club=club).select_related("role").first()


def can_see_members(user, club):
    """True when ``user`` may see ``club``'s member list (the Manage section).

    A thin wrapper over Group D's ``user_has_club_permission``: anyone whose
    active role can approve or manage members, including D's "president acts
    until someone else holds the flag" fallback. Anonymous visitors get
    False. Used for the Profile "Manage" links; the club page itself uses
    the ``can_approve`` / ``can_manage`` flags Group D's view computes.
    """
    if not user.is_authenticated:
        return False
    return user_has_club_permission(user, club, "can_approve_members") or (
        user_has_club_permission(user, club, "can_manage_members")
    )


def _transfer_shell_allowed(user, club):
    """Who may open the transfer-presidency page: the club's active rank-1 member."""
    return ClubMembership.objects.filter(
        user=user, club=club, status=ClubMembership.Status.ACTIVE, role__rank=1
    ).exists()


def _visible_club_or_404(club_id):
    """An approved club; pending or rejected is a 404."""
    return get_object_or_404(Club.objects.visible(), pk=club_id)


def _spots_text(event, registered):
    """The card's availability line: open to everyone, N spots left, or full."""
    if event.capacity is None:
        return "Open to everyone"
    left = event.capacity - registered
    if left > 0:
        return f"{left} spot{'s' if left != 1 else ''} left"
    return "Full, waitlist open" if event.waitlist_cap else "Full"


def _event_place(event):
    """The resource's name if the event has one, else building and detail."""
    if event.resource_id:
        return event.resource.name
    parts = [event.building.name if event.building_id else "", event.location_detail]
    return " · ".join(part for part in parts if part)


def _featured_cards():
    """The "Featured this week" carousel: ``club_discovery.featured_clubs`` plus
    what a card shows beyond the club and its soonest event: the place and the
    spots left. Two queries however many cards (the event list, then one grouped
    registration count)."""
    featured = featured_clubs()
    registered = dict(
        EventRegistration.objects.filter(
            event_id__in=[item.event.pk for item in featured],
            status=EventRegistration.Status.REGISTERED,
        )
        .values_list("event_id")
        .annotate(total=Count("id"))
    )
    return [
        {
            "club": item.club,
            "event": item.event,
            "place": _event_place(item.event),
            "spots": _spots_text(item.event, registered.get(item.event.pk, 0)),
        }
        for item in featured
    ]


def _category_tiles():
    """``(tiles, total)``: one tile per interest that has an approved club, with
    its count, in the model's order, and the number of approved clubs overall.
    An interest with no clubs gets no tile (it would open an empty list)."""
    counts = dict(Club.objects.visible().values_list("category").annotate(total=Count("id")))
    tiles = [
        {"value": value, "label": label, "count": counts[value]}
        for value, label in Club.Category.choices
        if counts.get(value)
    ]
    return tiles, sum(counts.values())


def _clubs_url(**params):
    """/clubs/ with only the non-empty parameters, URL-encoded."""
    params = {name: value for name, value in params.items() if value}
    return reverse("club_list") + (f"?{urlencode(params)}" if params else "")


@require_safe
def club_list(request):
    """The Clubs home (Phase 18 task 7): find clubs by search or interest.

    ``?q=`` searches name and description, ``?category=`` narrows to one
    interest (an unknown value is ignored), ``?page=`` pages the 12-per-page
    card grid. With neither a search nor an interest the page also shows the
    "Featured this week" carousel and the "Browse by interest" tiles; with one,
    it is just the filtered grid with a way back. Only approved clubs ever
    appear. No sign-in is needed.
    """
    query = request.GET.get("q", "").strip()
    category = request.GET.get("category", "")
    if category not in Club.Category.values:
        category = ""
    clubs = Club.objects.visible().annotate(active_member_count=_ACTIVE_MEMBERS).order_by("name")
    if query:
        clubs = clubs.filter(Q(name__icontains=query) | Q(description__icontains=query))
    if category:
        clubs = clubs.filter(category=category)
    page = Paginator(clubs, CLUBS_PER_PAGE).get_page(request.GET.get("page"))

    context = {
        "page_obj": page,
        "query": query,
        "category": category,
        "category_label": Club.Category(category).label if category else "",
        "is_home": not query and not category,
        "chips": [
            {
                "label": label,
                "url": _clubs_url(q=query, category=value) + "#all-clubs",
                "current": value == category,
            }
            for value, label in Club.Category.choices
        ],
        "all_url": _clubs_url(q=query) + "#all-clubs",
        "clear_url": reverse("club_list"),
        "prev_url": (
            _clubs_url(q=query, category=category, page=page.previous_page_number()) + "#all-clubs"
            if page.has_previous()
            else ""
        ),
        "next_url": (
            _clubs_url(q=query, category=category, page=page.next_page_number()) + "#all-clubs"
            if page.has_next()
            else ""
        ),
    }
    if context["is_home"]:
        context["featured"] = _featured_cards()
        context["tiles"], context["total_clubs"] = _category_tiles()
    return render(request, "resources/club_list.html", context)


@require_safe
def club_members(request, club_id):
    """Old members-page URL: a 302 to the club page's Manage section.

    Member management moved onto the club page (owner decision, Q10), where
    Group D's view supplies the lists and decides who sees them. A pending
    or rejected club is still a 404.
    """
    club = _visible_club_or_404(club_id)
    return redirect(reverse("club_detail", args=[club.pk]) + "#manage")


@require_safe
@login_required
def club_transfer(request, club_id):
    """Transfer-presidency page: other active members as the choice list.

    404 unless approved; 403 unless ``_transfer_shell_allowed``. The form
    posts to Group D's ``club_transfer_submit``.
    """
    club = _visible_club_or_404(club_id)
    if not _transfer_shell_allowed(request.user, club):
        raise PermissionDenied
    candidates = (
        ClubMembership.objects.filter(club=club, status=ClubMembership.Status.ACTIVE)
        .exclude(user=request.user)
        .exclude(role__rank=1)
        .select_related("user", "role")
        .order_by(*_MEMBER_ORDER)
    )
    return render(request, "resources/club_transfer.html", {"club": club, "candidates": candidates})


@require_safe
@login_required
def club_leave_confirm(request, club_id):
    """ "Leave <club>?" confirm page for an active member.

    Its form posts to Group D's ``club_leave``, which applies the rules
    (a president who leaves starts succession).
    404 unless approved. A signed-in viewer who isn't an active member is
    redirected to the club page, which shows their real standing.
    """
    club = _visible_club_or_404(club_id)
    membership = _viewer_membership(request.user, club)
    if membership is None or membership.status != ClubMembership.Status.ACTIVE:
        return redirect("club_detail", club_id=club.pk)
    return render(request, "resources/club_leave.html", {"club": club, "membership": membership})

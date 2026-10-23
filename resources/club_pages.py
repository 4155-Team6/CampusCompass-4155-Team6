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

import re
from urllib.parse import urlencode

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, F, Min, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_safe

from .club_discovery import featured_clubs
from .clubs import user_has_club_permission
from .events import visible_events_for
from .models import Club, ClubMembership, Event

CLUBS_PER_PAGE = 12

# distinct: the clubs list also joins events (for the next-event sort), which would repeat each row.
_ACTIVE_MEMBERS = Count(
    "memberships", filter=Q(memberships__status=ClubMembership.Status.ACTIVE), distinct=True
)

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


TONES = ("acc", "quiet", "rest", "food", "mute")
FEATURED_SHOWN = 4  # the board's Featured row is four cards wide


def club_initials(name):
    """Up to two capital letters from the first two words ("Debate & Discourse Society" -> "DD")."""
    words = re.findall(r"[A-Za-z0-9]+", name)
    return ("".join(word[0] for word in words[:2]) or name[:1]).upper()


def _next_public_events(club_ids, now):
    """``{club_id: Event}``: each club's soonest upcoming event that a signed-out visitor could see
    (active, not members-only), in one query."""
    found = {}
    upcoming = (
        visible_events_for(None)
        .filter(club_id__in=club_ids, status=Event.Status.ACTIVE, end_time__gte=now)
        .order_by("start_time", "id")
    )
    for event in upcoming:
        found.setdefault(event.club_id, event)
    return found


def club_cards(user, clubs, now, *, events=None):
    """The Clubs home cards for ``clubs`` (each with ``active_member_count``): the club, its
    initials and tone, its member count, the viewer's membership status (``active`` and ``requested`` change the button; anything else, or
    ``none``, is Join) and its next public event (or None). ``events`` may carry those already (the Featured
    row has them); otherwise one query finds them. Two queries however many clubs."""
    ids = [club.pk for club in clubs]
    states = {}
    if user.is_authenticated:
        states = dict(
            ClubMembership.objects.filter(user=user, club_id__in=ids).values_list(
                "club_id", "status"
            )
        )
    events = _next_public_events(ids, now) if events is None else events
    return [
        {
            "club": club,
            "initials": club_initials(club.name),
            "tone": TONES[club.pk % len(TONES)],
            "members": club.active_member_count,
            "state": states.get(club.pk, "none"),
            "event": events.get(club.pk),
        }
        for club in clubs
    ]


def _featured_cards(user, now):
    """The Featured row: ``club_discovery.featured_clubs`` (clubs hosting an event in the next 7
    days, soonest first), the first ``FEATURED_SHOWN`` of them as cards. Three queries."""
    featured = featured_clubs(now)[:FEATURED_SHOWN]
    counted = {
        club.pk: club
        for club in Club.objects.filter(pk__in=[item.club.pk for item in featured]).annotate(
            active_member_count=_ACTIVE_MEMBERS
        )
    }
    clubs = [counted[item.club.pk] for item in featured]
    return club_cards(user, clubs, now, events={item.club.pk: item.event for item in featured})


def _clubs_url(**params):
    """/clubs/ with only the non-empty parameters, URL-encoded."""
    params = {name: value for name, value in params.items() if value}
    return reverse("club_list") + (f"?{urlencode(params)}" if params else "")


@require_safe
def club_list(request):
    """The Clubs home (Phase 18 task 7): find clubs by search or interest.

    ``?q=`` searches name and description, ``?category=`` narrows to one
    interest (an unknown value is ignored), ``?page=`` pages the 12-per-page
    card grid (clubs with an event coming up first, soonest first). With neither
    a search nor an interest the page also shows the Featured row (clubs with an
    event in the next 7 days); with one, it is just the filtered grid with a way
    back. Only approved clubs ever appear. No sign-in is needed, and a card's
    Join is a POST to ``club_join``.
    """
    query = request.GET.get("q", "").strip()
    category = request.GET.get("category", "")
    if category not in Club.Category.values:
        category = ""
    now = timezone.now()
    # Clubs with an event coming up first, soonest first; the rest by name. Only public events count,
    # the same ones the cards show.
    clubs = (
        Club.objects.visible()
        .annotate(
            active_member_count=_ACTIVE_MEMBERS,
            next_event_at=Min(
                "events__start_time",
                filter=Q(
                    events__status=Event.Status.ACTIVE,
                    events__end_time__gte=now,
                    events__members_only=False,
                ),
            ),
        )
        .order_by(F("next_event_at").asc(nulls_last=True), "name")
    )
    if query:
        clubs = clubs.filter(Q(name__icontains=query) | Q(description__icontains=query))
    if category:
        clubs = clubs.filter(category=category)
    page = Paginator(clubs, CLUBS_PER_PAGE).get_page(request.GET.get("page"))

    context = {
        "page_obj": page,
        "cards": club_cards(request.user, list(page), now),
        "club_total": page.paginator.count,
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
        context["featured"] = _featured_cards(request.user, now)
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
    # The initials and tone beside each name (Phase 20l); same people, same order.
    rows = [
        {
            "candidate": candidate,
            "initials": club_initials(candidate.user.get_full_name() or candidate.user.username),
            "tone": TONES[candidate.user_id % len(TONES)],
        }
        for candidate in candidates
    ]
    return render(
        request,
        "resources/club_transfer.html",
        {"club": club, "candidates": candidates, "rows": rows},
    )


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

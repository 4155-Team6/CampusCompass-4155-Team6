"""Club screens for students (Group B): browse and club detail (Phase 5A),
plus the Phase 6-UI membership screens as page shells.

Which clubs students may see is Group D's rule, so every query here starts
from ``Club.objects.visible()`` rather than filtering on status itself.
Registration (``register_club_view``) is Group D's view; these pages only
link to it.

Phase 6-UI shells (owner decision, 2026-09-29): Group D's membership
functions (``request_to_join``, ``approve_request``, ``leave_club``,
``transfer_presidency`` and the rest, plan §4 D2) and permission helpers
(§4 D3) don't exist yet. So the members, transfer and leave pages only read
existing rows, every membership action is a disabled "Coming soon" control,
and no view here accepts a POST (``require_safe``: anything but GET/HEAD is
a 405). Nothing on these pages creates, changes or deletes a row.
"""

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, F, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_safe

from .models import Club, ClubMembership

_ACTIVE_MEMBERS = Count("memberships", filter=Q(memberships__status=ClubMembership.Status.ACTIVE))

# Active members listed by role rank (members with no role last), then username.
_MEMBER_ORDER = (F("role__rank").asc(nulls_last=True), "user__username")


def _viewer_membership(user, club):
    """The signed-in viewer's membership row on ``club`` (any status), or None."""
    if not user.is_authenticated:
        return None
    return ClubMembership.objects.filter(user=user, club=club).select_related("role").first()


def is_president_or_staff(user, club):
    """PLACEHOLDER permission check for the Phase 6 shells. Swap it out later.

    True for site staff, and for a user whose membership on ``club`` is
    ``active`` with a rank-1 role (the president), read straight from the
    existing ``ClubMembership`` / ``ClubRole`` rows. Everyone else, including
    anonymous visitors, gets False.

    This is deliberately narrower than the real rules, so it never shows a
    member list to someone who shouldn't see it. It knows nothing about vice
    presidents, ``can_approve_members`` / ``can_manage_members``, or the
    "president approves until someone else can" fallback; those are Group
    D's rules. When Group D's helpers land (plan §4 D3), replace this:

    - members page and the Profile "Members" link:
      ``user_can_approve_members(user, club) or user_can_manage_members(user, club)``
    - transfer page: the president check that goes with ``transfer_presidency``
    """
    if not user.is_authenticated:
        return False
    if user.is_staff:
        return True
    return ClubMembership.objects.filter(
        user=user, club=club, status=ClubMembership.Status.ACTIVE, role__rank=1
    ).exists()


def _visible_club_or_404(pk):
    """An approved club with its active member count; pending or rejected is a 404."""
    return get_object_or_404(
        Club.objects.visible().annotate(active_member_count=_ACTIVE_MEMBERS), pk=pk
    )


@require_safe
def club_list(request):
    """Every approved club by name, each with its number of active members."""
    clubs = Club.objects.visible().annotate(active_member_count=_ACTIVE_MEMBERS).order_by("name")
    return render(request, "resources/club_list.html", {"clubs": clubs})


@require_safe
def club_detail(request, pk):
    """An approved club's page. Pending and rejected clubs are a 404.

    Shows the active member count and the viewer's own standing. There is
    deliberately no member list here: who belongs to a club is only shown on
    the members page, to people who pass ``is_president_or_staff``.

    Phase 6 shell: "Request to join" (signed in, not active or requested)
    and "Leave club" (active member) are disabled until Group D's
    ``request_to_join`` / ``leave_club`` exist. Anonymous visitors get a
    Sign in link instead. ``awaiting_president_confirmation`` and
    ``is_nominee`` are always False until Group D adds
    ``Club.awaiting_president_confirmation`` and ``Club.nominated_president``
    (plan §4 D3), so the succession banner never shows yet.
    """
    club = _visible_club_or_404(pk)
    return render(
        request,
        "resources/club_detail.html",
        {
            "club": club,
            "membership": _viewer_membership(request.user, club),
            "can_see_members": is_president_or_staff(request.user, club),
            # Always False: waiting on Group D's Club.awaiting_president_confirmation.
            "awaiting_president_confirmation": False,
            # Always False: waiting on Group D's Club.nominated_president.
            "is_nominee": False,
        },
    )


@require_safe
@login_required
def club_members(request, pk):
    """Members page shell: active members, pending requests, disabled actions.

    404 unless the club is approved; 403 unless ``is_president_or_staff``
    (the placeholder for Group D's ``user_can_approve_members`` /
    ``user_can_manage_members``). Approve, Decline, Add member and Remove
    are all disabled. Remove is never offered on a rank-1 (president) row or
    on the viewer's own row.
    """
    club = _visible_club_or_404(pk)
    if not is_president_or_staff(request.user, club):
        raise PermissionDenied
    memberships = ClubMembership.objects.filter(club=club).select_related("user", "role")
    return render(
        request,
        "resources/club_members.html",
        {
            "club": club,
            "members": memberships.filter(status=ClubMembership.Status.ACTIVE).order_by(
                *_MEMBER_ORDER
            ),
            "join_requests": memberships.filter(status=ClubMembership.Status.REQUESTED).order_by(
                "user__username"
            ),
        },
    )


@require_safe
@login_required
def club_transfer(request, pk):
    """Transfer-presidency page shell: the club's other active members as a
    disabled choice.

    404 unless approved; 403 unless ``is_president_or_staff``. Rank-1 rows
    and the viewer are left out of the list because the presidency can't be
    handed to the current president. That is display only; the real rules
    stay in Group D's ``transfer_presidency``.
    """
    club = _visible_club_or_404(pk)
    if not is_president_or_staff(request.user, club):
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
def club_leave(request, pk):
    """Leave-club confirm page shell for an active member, with a disabled button.

    404 unless approved. A signed-in viewer who isn't an active member is
    redirected to the club page, which shows their real standing: there is
    nothing for them to leave, and the redirect reveals nothing the club
    page doesn't.
    """
    club = _visible_club_or_404(pk)
    membership = _viewer_membership(request.user, club)
    if membership is None or membership.status != ClubMembership.Status.ACTIVE:
        return redirect("club_detail", pk=club.pk)
    return render(request, "resources/club_leave.html", {"club": club, "membership": membership})

"""Club screens for students (Group B): the clubs list, plus the helper pages
around Group D's club page.

The club page itself (``/clubs/<club_id>/``) is Group D's ``club_detail``
view in ``resources/views.py``, rendered with Group B's
``resources/club_detail.html``; its Manage section posts to Group D's
membership views. The pages here only read rows and never accept a POST
(``require_safe``: anything but GET/HEAD is a 405):

- ``club_members``: the old members page, now a redirect to the club page's
  Manage section, kept so existing links keep working.
- ``club_transfer``: a disabled "Coming soon" shell until Group D adds
  ``transfer_presidency`` (07-pwa-and-phase6-plan.md §4.3 D-2).
- ``club_leave_confirm``: a confirm step whose form posts to Group D's
  ``club_leave``.

Which clubs students may see is Group D's rule, so every query here starts
from ``Club.objects.visible()``, and who may see member data is decided by
Group D's ``user_has_club_permission``.
"""

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, F, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_safe

from .clubs import user_has_club_permission
from .models import Club, ClubMembership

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
    """Who may open the transfer-presidency shell: the club's active rank-1 member.

    Group D has no transfer function or permission flag yet (D-2), so this
    is a display gate only, read from existing rows. Replace it with the
    check Group D names alongside ``transfer_presidency``.
    """
    return ClubMembership.objects.filter(
        user=user, club=club, status=ClubMembership.Status.ACTIVE, role__rank=1
    ).exists()


def _visible_club_or_404(club_id):
    """An approved club; pending or rejected is a 404."""
    return get_object_or_404(Club.objects.visible(), pk=club_id)


@require_safe
def club_list(request):
    """Every approved club by name, each with its number of active members."""
    clubs = Club.objects.visible().annotate(active_member_count=_ACTIVE_MEMBERS).order_by("name")
    return render(request, "resources/club_list.html", {"clubs": clubs})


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
    """Transfer-presidency page shell: the club's other active members as a
    disabled choice.

    404 unless approved; 403 unless ``_transfer_shell_allowed``. Rank-1 rows
    and the viewer are left out of the list because the presidency can't be
    handed to the current president. That is display only; the real rules
    will be Group D's ``transfer_presidency``.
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
    (a president can't leave yet; D's message says so on the club page).
    404 unless approved. A signed-in viewer who isn't an active member is
    redirected to the club page, which shows their real standing.
    """
    club = _visible_club_or_404(club_id)
    membership = _viewer_membership(request.user, club)
    if membership is None or membership.status != ClubMembership.Status.ACTIVE:
        return redirect("club_detail", club_id=club.pk)
    return render(request, "resources/club_leave.html", {"club": club, "membership": membership})

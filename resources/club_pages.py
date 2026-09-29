"""Club screens for students (Phase 5A, Group B): browse and club detail.

Which clubs students may see is Group D's rule, so every query here starts
from ``Club.objects.visible()`` rather than filtering on status itself.
Registration (``register_club_view``) is Group D's view; these pages only
link to it.
"""

from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, render

from .models import Club, ClubMembership

_ACTIVE_MEMBERS = Count("memberships", filter=Q(memberships__status=ClubMembership.Status.ACTIVE))


def club_list(request):
    """Every approved club by name, each with its number of active members."""
    clubs = Club.objects.visible().annotate(active_member_count=_ACTIVE_MEMBERS).order_by("name")
    return render(request, "resources/club_list.html", {"clubs": clubs})


def club_detail(request, pk):
    """An approved club's page. Pending and rejected clubs are a 404.

    Shows the active member count and the viewer's own standing. There is
    deliberately no member list.
    """
    club = get_object_or_404(
        Club.objects.visible().annotate(active_member_count=_ACTIVE_MEMBERS), pk=pk
    )
    membership = None
    if request.user.is_authenticated:
        membership = (
            ClubMembership.objects.filter(user=request.user, club=club)
            .select_related("role")
            .first()
        )
    return render(request, "resources/club_detail.html", {"club": club, "membership": membership})

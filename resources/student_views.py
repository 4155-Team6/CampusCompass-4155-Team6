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

Phase 5 shells (owner decision, 2026-09-30): the ``Tip``, ``Favorite`` and
``Notification`` models exist, but Group A hasn't built ``create_tip``,
``favorites_for`` or ``notify`` yet, so submitting a tip, favouriting
something, the Saved sections and the notifications page stay disabled or
empty placeholders. Nothing here writes data. ``resource_detail`` does
read the most recent existing ``Tip`` (seeded or otherwise) — display,
unlike submission, doesn't need ``create_tip`` to exist.
"""

from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_safe

from .club_pages import can_see_members
from .models import Building, Club, ClubMembership, Resource
from .rate_limit import SUBMISSION_CAP, collect_submission_times


def events_placeholder(request):
    """The Events tab until club events arrive in Phase 7."""
    return render(request, "resources/events.html")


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
    the most recent tip, if any (Tip.Meta.ordering is -created_at, so
    .first() is the latest with no extra sorting logic needed here).
    Submitting a tip is still disabled (create_tip doesn't exist yet) —
    this only reads what's already there, same as ranking.py does.
    """
    resource = get_object_or_404(
        Resource.objects.select_related("building").prefetch_related("categories"), pk=pk
    )
    return render(
        request,
        "resources/resource_detail.html",
        {"resource": resource, "latest_tip": resource.tip_set.first()},
    )


@require_safe
@login_required
def notifications_placeholder(request):
    """The bell's page, a "Coming soon" placeholder until Group A's
    ``Notification`` model and ``notify()`` exist (Phase 5 task 9).

    Laid out like the design reference's Notifications card. Signed-in only,
    like the real page will be; the bell that links here only shows when
    signed in.
    """
    return render(request, "resources/notifications.html")

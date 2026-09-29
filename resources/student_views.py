"""Student-facing pages (Phase 5A, Group B): nav placeholders, profile,
place detail pages and the report-a-problem form.

Club screens live in ``resources/club_pages.py``. Sign-in and sign-out use
Django's own ``LoginView`` / ``LogoutView``, wired in ``resources/urls.py``.

These views call other groups' code and show its errors rather than
re-implementing the rules: the submission cap is enforced by ``Report.save``
(Group D's ``rate_limit.assert_can_submit``), and the profile's submission
count comes from ``rate_limit.collect_submission_times``.

Students are never shown a Near Me score or the structured
``typical_open_time`` / ``typical_close_time`` fields; detail pages show the
free-text ``hours`` field only.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render

from .club_pages import is_president_or_staff
from .models import Building, Club, ClubMembership, Report, Resource
from .rate_limit import SUBMISSION_CAP, SubmissionLimitExceeded, collect_submission_times
from .student_forms import ReportForm

# Report target types students can report from the site, mapped to the model
# and detail-page URL name. Parking is left out while parking is on hold
# (owner decision, 2026-09-29), so /report/parking/<id>/ is a 404.
REPORT_TARGETS = {
    Report.TargetType.BUILDING: (Building, "building_detail"),
    Report.TargetType.RESOURCE: (Resource, "resource_detail"),
}

REPORT_THANKS = "Thanks, your report was sent to the site team."


def events_placeholder(request):
    """The Events tab until club events arrive in Phase 7."""
    return render(request, "resources/events.html")


def saved_placeholder(request):
    """The Saved tab until favourites arrive in Phase 5B.

    Not login-protected: it is a nav tab, so an anonymous visitor sees a
    sign-in prompt instead of being redirected away.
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

    Each club name links to its club page, and clubs where the user passes
    ``club_pages.is_president_or_staff`` also get a "Members" link.
    """
    user = request.user
    if not user.is_authenticated:
        return render(request, "resources/profile.html")
    memberships = (
        ClubMembership.objects.filter(user=user, club__in=Club.objects.visible())
        .select_related("club", "role")
        .order_by("club__name")
    )
    # Phase 6 shell: which clubs get a "Members" link. is_president_or_staff
    # is the placeholder for Group D's permission helpers (see club_pages).
    members_link_club_ids = {m.club_id for m in memberships if is_president_or_staff(user, m.club)}
    registered_clubs = Club.objects.filter(submitted_by=user).order_by("name")
    return render(
        request,
        "resources/profile.html",
        {
            "memberships": memberships,
            "members_link_club_ids": members_link_club_ids,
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
    """A resource's page: categories, where it is, hours and description."""
    resource = get_object_or_404(
        Resource.objects.select_related("building").prefetch_related("categories"), pk=pk
    )
    return render(request, "resources/resource_detail.html", {"resource": resource})


@login_required
def report_problem(request, target_type, target_id):
    """Show and handle the "Report a problem" form for a building or resource.

    An unknown ``target_type`` (including ``parking``, for now) or a missing
    target is a 404 before any form handling, so no row can be created for
    it. ``Report.save`` raises ``SubmissionLimitExceeded`` when the user is
    at the combined cap; its message (which names the date the user can
    submit again) is shown on the form and nothing is saved.
    """
    try:
        model, detail_url_name = REPORT_TARGETS[target_type]
    except KeyError:
        raise Http404("Unknown report target.") from None
    target = get_object_or_404(model, pk=target_id)

    if request.method == "POST":
        form = ReportForm(request.POST)
        if form.is_valid():
            report = Report(
                user=request.user,
                target_type=target_type,
                target_id=target.pk,
                description=form.cleaned_data["description"],
            )
            try:
                report.save()
            except SubmissionLimitExceeded as error:
                form.add_error(None, error)
            else:
                messages.success(request, REPORT_THANKS)
                return redirect(detail_url_name, pk=target.pk)
    else:
        form = ReportForm()

    return render(
        request,
        "resources/report_form.html",
        {
            "form": form,
            "target": target,
            "target_label": Report.TargetType(target_type).label.lower(),
            "detail_url_name": detail_url_name,
        },
    )

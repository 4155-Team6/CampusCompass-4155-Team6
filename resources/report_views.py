"""My reports, the "add my voice" and "reopen" actions, and the form's live suggestions. The
report form itself is ``views.submit_report``."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST, require_safe

from . import my_reports as my_report_cards
from .contacts import contact_for_target
from .models import Report
from .report_actions import add_voice, mine, reopen
from .report_issues import similar_reports
from .report_picker import chosen_place


def place_url(target_type, target_id):
    """The place's page, opened on its known issues. Parking has no page, so it is the map."""
    if target_type == Report.TargetType.PARKING:
        return reverse("map")
    page = reverse(f"{target_type}_detail", args=[target_id])
    return f"{page}?tab=reports#known-issues"


@login_required
@require_POST
def report_voice(request, pk):
    """Add the signed-in student's voice to a report, then show the place it is about."""
    # A report the student may not see answers 404, like one that does not exist.
    report = get_object_or_404(
        Report.objects.shown_to(request.user), pk=pk, target_type__in=Report.PLACE_TYPES
    )
    if contact_for_target(report.target_type, report.target_id) is None:
        raise Http404
    try:
        created = add_voice(request.user, report)
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
    else:
        if created:
            messages.success(request, "Added your voice. Thanks for confirming the problem.")
        else:
            messages.info(request, "You've already added your voice to this one.")
    return redirect(place_url(report.target_type, report.target_id))


@login_required
@require_GET
def report_suggest(request):
    """The form's live suggestions: ``?target=kind:id&issue_type=&title=`` gives
    ``{"results": [...]}``, the same reports the duplicate check would offer on submit."""
    place = chosen_place(request.GET.get("target"))
    if place is None:
        return JsonResponse({"error": "Pick a place first."}, status=400)
    rows = similar_reports(
        place["kind"],
        place["pk"],
        request.GET.get("issue_type", ""),
        request.GET.get("title", "")[: Report.TITLE_MAX],
        user=request.user,
    )
    return JsonResponse(
        {
            "results": [
                {
                    "title": row["title"],
                    "students": row["students"],
                    "status_label": row["status_label"],
                    "voice_url": reverse("report_voice", args=[row["id"]]),
                }
                for row in rows
            ]
        }
    )


@require_safe
@login_required
def my_reports(request):
    """The student's own reports and the ones they added a voice to, newest change first."""
    show = my_report_cards.clean_filter(request.GET.get("show"))
    return render(
        request,
        "resources/my_reports.html",
        {
            "show": show,
            "filters": [(key, label) for key, (label, _) in my_report_cards.FILTERS.items()],
            "cards": my_report_cards.cards(request.user, show=show),
        },
    )


@login_required
@require_POST
def report_reopen(request, pk):
    """ "Still broken?": reopen a fixed report the student is behind. Safe to send twice."""
    report = get_object_or_404(mine(request.user), pk=pk)
    try:
        reopened = reopen(request.user, report)
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
    else:
        if reopened:
            messages.success(request, "Reopened. Staff will see it in their queue again.")
        else:
            messages.info(request, "This report is already open again.")
    return redirect("my_reports")

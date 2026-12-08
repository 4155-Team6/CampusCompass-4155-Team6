"""The "add my voice" action. The report form itself is ``views.submit_report``."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from .contacts import contact_for_target
from .models import Report
from .report_actions import add_voice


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
    report = get_object_or_404(Report, pk=pk, target_type__in=Report.PLACE_TYPES)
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

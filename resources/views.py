"""Student-facing views. Club registration is Phase 6; map/Near Me come later."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from resources.clubs import register_club
from resources.forms import ClubRegistrationForm
from resources.rate_limit import SubmissionLimitExceeded


@login_required
def register_club_view(request):
    if request.method == "POST":
        form = ClubRegistrationForm(request.POST)
        if form.is_valid():
            try:
                register_club(user=request.user, name=form.cleaned_data["name"])
            except SubmissionLimitExceeded as exc:
                form.add_error(None, exc)
            else:
                messages.success(
                    request,
                    "Your club was submitted and is pending approval.",
                )
                return redirect("club_register")
    else:
        form = ClubRegistrationForm()
    return render(request, "resources/club_register.html", {"form": form})

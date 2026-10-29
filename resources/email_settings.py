"""The "Notifications and email" page (docs/redesign/Email-Settings-Calendar.dc.html): which optional
emails a student gets. In-app notifications always appear; this only chooses what also reaches the
inbox. Account emails are listed as always on. Only choices that differ from a kind's default are
stored (``EmailPreference``)."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from . import calendar_feed
from .email_kinds import KINDS, listed_by_group
from .models import EmailPreference


def _saved_choices(user):
    return dict(EmailPreference.objects.filter(user=user).values_list("kind", "enabled"))


@login_required
@require_http_methods(["GET", "POST"])
def email_settings(request):
    """Show the kinds grouped as the board does, and save the checked ones (POST ``kinds``)."""
    user = request.user
    if request.method == "POST":
        wanted = set(request.POST.getlist("kinds"))
        saved = _saved_choices(user)
        for kind in KINDS.values():
            if not kind.can_turn_off:
                continue  # account emails cannot be turned off, whatever is posted
            enabled = kind.key in wanted
            if enabled == kind.default_on:
                EmailPreference.objects.filter(user=user, kind=kind.key).delete()
            elif saved.get(kind.key) != enabled:
                EmailPreference.objects.update_or_create(
                    user=user, kind=kind.key, defaults={"enabled": enabled}
                )
        messages.success(request, "Email settings saved.")
        return redirect("email_settings")
    saved = _saved_choices(user)
    groups = [
        {
            "name": group,
            "kinds": [
                {"kind": kind, "enabled": saved.get(kind.key, kind.default_on)} for kind in kinds
            ],
        }
        for group, kinds in listed_by_group()
    ]
    token = calendar_feed.existing_token(user)  # a page view never makes one
    links = calendar_feed.subscription_links(request, token) if token else None
    return render(request, "resources/email_settings.html", {"groups": groups, "calendar": links})


@login_required
@require_POST
def calendar_link_create(request):
    """ "Create calendar link": make the student's first calendar address (a second press changes
    nothing: "Make a new link" is the way to replace it)."""
    calendar_feed.token_for(request.user)
    messages.success(request, "Your calendar link is ready. Add it to your calendar app below.")
    return redirect("email_settings")


@login_required
@require_POST
def calendar_link_regenerate(request):
    """ "Make a new link": the calendar address changes and the old one stops working. The page asks
    first, because every calendar app subscribed to the old address has to be given the new one."""
    calendar_feed.regenerate_token(request.user)
    messages.success(
        request, "Your calendar link was replaced. The old one no longer works; subscribe again."
    )
    return redirect("email_settings")

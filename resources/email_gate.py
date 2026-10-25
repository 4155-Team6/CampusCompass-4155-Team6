"""Keeping unconfirmed accounts to browsing (docs/redesign/Verify-Reset.dc.html): until a student
confirms their email they cannot post tips, register for events or join clubs. ``confirmed_email_required``
wraps those POST views (after ``login_required``); ``unconfirmed_redirect`` is the same check for a view
that does its own sign-in handling."""

from functools import wraps

from django.contrib import messages
from django.shortcuts import redirect

from .accounts import email_is_confirmed


def unconfirmed_redirect(request):
    """None when ``request.user`` has confirmed their email; otherwise an error message and a
    redirect to the "check your email" page, where they can ask for the link again."""
    if email_is_confirmed(request.user):
        return None
    messages.error(
        request,
        f"Confirm your email first. We sent a link to {request.user.email or 'your address'}; "
        "you can ask for a new one here.",
    )
    return redirect("email_confirm_sent")


def confirmed_email_required(view):
    """Refuse the view for a signed-in student whose email is not confirmed."""

    @wraps(view)
    def wrapped(request, *args, **kwargs):
        return unconfirmed_redirect(request) or view(request, *args, **kwargs)

    return wrapped

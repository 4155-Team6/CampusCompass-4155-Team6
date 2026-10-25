"""Email confirmation and password reset pages (docs/redesign/Verify-Reset.dc.html).

Confirmation: ``email_confirm_sent`` ("Check your email"), ``email_confirm_resend``, ``email_confirm``
(the link), ``email_change`` ("Wrong address? Change it"). Reset: ``password_reset`` (the form; the
same answer whether or not the address has an account), ``password_reset_confirm`` (the link, then
the new password) and ``password_reset_complete``. The tokens live in ``email_confirmation.py`` and
``password_reset.py``.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import SetPasswordForm
from django.core.exceptions import ValidationError
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from . import email_confirmation, password_reset
from .account_forms import validate_campus_email
from .accounts import email_flag_confirmed, mark_email_confirmed, remember_email_state
from .auth_rate_limit import limit_password_reset
from .emailing import run_in_background

RESET_SENT = (
    "If that address has an account, a link is on its way. Check your inbox and your spam folder."
)


def _wait_text(seconds):
    if seconds >= 60 * 60:
        return "a while"
    if seconds <= 60:
        return f"{seconds} second{'s' if seconds != 1 else ''}"
    return f"{-(-seconds // 60)} minutes"


def _back(request, fallback):
    """Where to return after a button on any page (the banner's Resend): the posted ``next`` when it
    is on this site, else ``fallback``."""
    target = request.POST.get("next", "")
    allowed = url_has_allowed_host_and_scheme(target, {request.get_host()}, request.is_secure())
    return redirect(target if allowed and target else fallback)


# --- confirming the address ----------------------------------------------------------------------


@login_required
@require_safe
def email_confirm_sent(request):
    """ "Check your email": where the link went, with Resend and "Wrong address? Change it"."""
    if email_flag_confirmed(request.user):
        remember_email_state(request)
        return redirect("profile")
    return render(request, "registration/email_confirm_sent.html", {"address": request.user.email})


@login_required
@require_POST
def email_confirm_resend(request):
    """Send the confirmation link again, at most once a minute (and a few an hour) per address."""
    if email_flag_confirmed(request.user):
        remember_email_state(request)  # this session's banner was stale
        messages.info(request, "Your email is already confirmed.")
        return _back(request, "profile")
    wait = email_confirmation.allow_send("confirm", request.user.email)
    if wait:
        messages.error(
            request, f"A link was just sent. You can ask for another in {_wait_text(wait)}."
        )
    else:
        email_confirmation.send_confirmation(request.user)
        messages.success(
            request, f"We sent a new link to {request.user.email}. It works for 24 hours."
        )
    return _back(request, "email_confirm_sent")


@require_http_methods(["GET", "POST"])
def email_confirm(request, token):
    """The link in the email. Opening it (GET) only shows a page with a "Confirm my email" button,
    so a mail scanner or link preview cannot use the link up; pressing the button (POST) confirms the
    address, or moves the account to the new one, and says so. An expired, used or altered link says
    that, and offers a new one."""
    if request.method == "GET":
        outcome = email_confirmation.read_token(token)
        if outcome.status != "unusable":
            return render(
                request,
                "registration/email_confirm_prompt.html",
                {"changing": outcome.status == "changed", "address": outcome.address},
            )
    else:
        outcome = email_confirmation.use_token(token)
    if request.user.is_authenticated and (
        outcome.user is None or outcome.user.pk == request.user.pk
    ):
        remember_email_state(request)
    if outcome.status == "unusable":
        already = request.user.is_authenticated and email_flag_confirmed(request.user)
        return render(
            request,
            "registration/email_confirm_result.html",
            {"ok": False, "already": already},
        )
    return render(
        request,
        "registration/email_confirm_result.html",
        {"ok": True, "changed": outcome.status == "changed", "address": outcome.user.email},
    )


@login_required
@require_http_methods(["GET", "POST"])
def email_change(request):
    """ "Wrong address? Change it": a confirmation goes to the new address first, and the account
    keeps the old one until that link is used."""
    error, value = "", ""
    if request.method == "POST":
        value = request.POST.get("email", "").strip().lower()
        try:
            new_address = validate_campus_email(value, exclude_user=request.user)
        except ValidationError as problem:
            error = problem.messages[0]
        else:
            if new_address == request.user.email.lower():
                error = (
                    "That is the address on your account already. Use Resend email to get its link."
                )
            elif wait := email_confirmation.allow_send("confirm", new_address):
                error = (
                    f"A link was just sent there. You can ask for another in {_wait_text(wait)}."
                )
            else:
                email_confirmation.send_confirmation(request.user, to=new_address)
                return render(
                    request,
                    "registration/email_confirm_sent.html",
                    {"address": new_address, "changing": True},
                )
    return render(request, "registration/email_change.html", {"error": error, "value": value})


# --- forgot password -----------------------------------------------------------------------------


def _mail_reset_links(address):
    for user in password_reset.users_for_email(address):
        password_reset.send_reset_link(user)


@limit_password_reset
@require_http_methods(["GET", "POST"])
def password_reset_request(request):
    """ "Reset your password": ask for a link by campus email. The answer is the same whether or not
    the address has an account, the mail is sent after the response, and at most one a minute (and a
    few an hour) goes to an address, so the form tells a stranger nothing and cannot flood an inbox.
    """
    if request.method == "POST":
        address = request.POST.get("email", "").strip()
        if address and "@" in address and not email_confirmation.allow_send("reset", address):
            run_in_background(_mail_reset_links, address)
        return render(request, "registration/password_reset.html", {"sent": True, "value": address})
    return render(request, "registration/password_reset.html", {})


@require_http_methods(["GET", "POST"])
def password_reset_confirm(request, uidb64, token):
    """The link in the reset email: the new-password form, or "expired or already used". Saving
    sets the password (which ends every other session), counts the address as confirmed (the link
    proves it is theirs) and goes to the done page."""
    user = password_reset.user_from_link(uidb64, token)
    if user is None:
        response = render(request, "registration/password_reset_confirm.html", {"valid": False})
    else:
        form = SetPasswordForm(user, request.POST or None)
        if request.method == "POST" and form.is_valid():
            form.save()
            mark_email_confirmed(user)
            return redirect("password_reset_complete")
        response = render(
            request, "registration/password_reset_confirm.html", {"valid": True, "form": form}
        )
    response["Referrer-Policy"] = "no-referrer"  # the token is in the address; do not pass it on
    return response


@require_safe
def password_reset_complete(request):
    return render(request, "registration/password_reset_complete.html")

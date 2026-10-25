"""Password reset by emailed link (docs/redesign/Verify-Reset.dc.html).

Django's own ``default_token_generator`` makes the link: it signs the user, their current password
hash and last login, so it works once (changing the password changes the hash) and for
``settings.PASSWORD_RESET_TIMEOUT`` seconds (one hour). Nothing is stored. Changing the password also
ends every other session, because Django ties a session to the password hash.
"""

from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

from .emailing import absolute_url, send_app_email


def users_for_email(address):
    """Active accounts with a usable password whose email is ``address`` (any case)."""
    return [
        user
        for user in get_user_model().objects.filter(email__iexact=address.strip(), is_active=True)
        if user.has_usable_password()
    ]


def send_reset_link(user):
    """Email ``user`` a link to choose a new password."""
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    link = absolute_url(
        reverse("password_reset_confirm", args=[uid, default_token_generator.make_token(user)])
    )
    return send_app_email(
        "password_reset",
        user.email,
        "Reset your password",
        "email/password_reset.html",
        {"cta_url": link, "cta_label": "Choose a new password"},
        user=user,
    )


def user_from_link(uidb64, token):
    """The user a reset link is for, or None when it is malformed, expired or already used."""
    try:
        user = get_user_model().objects.get(
            pk=urlsafe_base64_decode(uidb64).decode(), is_active=True
        )
    except (TypeError, ValueError, OverflowError, get_user_model().DoesNotExist):
        return None
    return user if default_token_generator.check_token(user, token) else None

"""Confirming an email address, and the limits on sending links (docs/redesign/Verify-Reset.dc.html).

The confirmation link carries a signed, time-limited token (24 hours) holding the user, the address
they had when it was made and the address it confirms. Nothing about it is stored: it is single use
because using it changes what it says. Confirming sets ``ProfileDetails.email_verified``; once the
address is confirmed the same link is "already used". The same token changes an address (the
"Wrong address? Change it" step) because ``to`` may differ from ``from``; it only works while the
account still has the ``from`` address, so an old link cannot move the address back.

``allow_send`` is the "at most once a minute per address, and a few per hour" limit. Its counters
live in Django's default cache (local memory per process, like the sign-in limits).
"""

import hashlib
import time
from dataclasses import dataclass

from django.contrib.auth import get_user_model
from django.core import signing
from django.core.cache import cache
from django.urls import reverse

from .accounts import email_flag_confirmed, mark_email_confirmed
from .emailing import absolute_url, send_app_email

SALT = "campus-compass-confirm-email"
CONFIRM_MAX_AGE_SECONDS = 24 * 60 * 60
MIN_SECONDS_BETWEEN_EMAILS = 60
EMAILS_PER_HOUR = 5


def make_token(user, *, to=None) -> str:
    """A confirmation token for ``user``: for their current address, or for ``to`` (a change)."""
    current = user.email.lower()
    return signing.dumps({"u": user.pk, "from": current, "to": (to or current).lower()}, salt=SALT)


@dataclass
class Outcome:
    """What a confirmation link does: ``status`` is ``confirmed``, ``changed`` (a new address was
    confirmed) or ``unusable`` (expired, already used, tampered with, or the address was taken).
    ``address`` is the address the link confirms."""

    status: str
    user: object = None
    address: str = ""


def read_token(token, *, apply=False) -> Outcome:
    """What the confirmation link ``token`` would do now; with ``apply`` it does it, once.

    Looking (``apply`` false) changes nothing, so a mail scanner or a link preview that opens the
    link cannot use it up: the page asks for a button press, and only that POST applies it."""
    try:
        data = signing.loads(token, salt=SALT, max_age=CONFIRM_MAX_AGE_SECONDS)
        user = get_user_model().objects.get(pk=data["u"], is_active=True)
        current, origin, target = user.email.lower(), data["from"], data["to"]
    except (signing.BadSignature, KeyError, get_user_model().DoesNotExist):
        return Outcome("unusable")
    if current == target and origin == target and not email_flag_confirmed(user):
        if apply:
            mark_email_confirmed(user)
        return Outcome("confirmed", user, target)
    if current == origin and origin != target:
        if get_user_model().objects.filter(email__iexact=target).exclude(pk=user.pk).exists():
            return Outcome("unusable")  # someone else took it since the link was made
        if apply:
            mark_email_confirmed(user, email=target)
        return Outcome("changed", user, target)
    return Outcome("unusable")


def use_token(token) -> Outcome:
    """Open a confirmation link and act on it: confirm (or change to) the address it names, once."""
    return read_token(token, apply=True)


def send_confirmation(user, *, to=None):
    """Email the confirmation link (to the user's address, or to ``to`` when they are changing it);
    returns the ``EmailLog`` row."""
    address = (to or user.email).lower()
    link = absolute_url(reverse("email_confirm", args=[make_token(user, to=address)]))
    return send_app_email(
        "verify_email",
        address,
        "Confirm your email",
        "email/verify_email.html",
        {
            "cta_url": link,
            "cta_label": "Confirm email",
            "changing": bool(to) and to.lower() != user.email.lower(),
        },
        user=user,
    )


def _key(scope, address, part):
    digest = hashlib.sha256(address.lower().encode()).hexdigest()[:24]
    return f"cc-mail:{scope}:{digest}:{part}"


def allow_send(scope, address) -> int:
    """Whether another ``scope`` email may go to ``address`` now: 0 if yes (and counts it), else how
    many seconds to wait (at most one a minute, and ``EMAILS_PER_HOUR`` an hour, per address)."""
    now = time.time()
    last = cache.get(_key(scope, address, "last"))
    if last is not None and now - last < MIN_SECONDS_BETWEEN_EMAILS:
        return int(MIN_SECONDS_BETWEEN_EMAILS - (now - last)) + 1
    hour_key = _key(scope, address, "hour")
    cache.add(hour_key, 0, timeout=60 * 60)
    if cache.get(hour_key, 0) >= EMAILS_PER_HOUR:
        return 60 * 60  # the exact wait is not worth tracking; the message says "later"
    try:
        cache.incr(hour_key)
    except ValueError:
        cache.set(hour_key, 1, timeout=60 * 60)
    cache.set(_key(scope, address, "last"), now, timeout=MIN_SECONDS_BETWEEN_EMAILS)
    return 0

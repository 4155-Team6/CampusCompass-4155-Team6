"""Self-service accounts and the Campus Compass ID (Phase 19h).

Built on Django's own ``User`` and auth; the extra per-user fields live on ``ProfileDetails``
(Phase 19f). Every user gets a ``ProfileDetails`` row the moment the user is saved (a ``post_save``
hook, so sign-up, the admin, ``createsuperuser`` and the seed all behave the same); the lazy
get-or-create in ``profile_for`` is only a fallback for rows that predate the hook.

The Campus Compass ID is a number this app hands out from 100001 upwards. It is **not** a UNCC
49er ID and proves nothing about who someone is (master plan section 6). It is read from a single
counter row locked with ``select_for_update``, so simultaneous sign-ups take turns and never read
the same value; the unique constraint on ``campus_id`` is the final guard.

New sign-ups are stored with ``email_verified=False``; ``resources/email_confirmation.py`` sends the
link that sets it, and the pages that post, register or join check ``email_is_confirmed``.
"""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from .models import CampusIdCounter, ProfileDetails

USERNAME_TAKEN = "That username is taken."
EMAIL_TAKEN = "An account with that email already exists."
SIGNUP_BUSY = "Sign-up is busy right now. Please try again in a moment."


def allowed_email_domains() -> tuple:
    """The sign-up email domains from ``settings.ALLOWED_EMAIL_DOMAINS`` (read on every call so
    ``override_settings`` works). Lowercase, without the "@"."""
    return tuple(domain.lower().lstrip("@") for domain in settings.ALLOWED_EMAIL_DOMAINS)


def email_domain_allowed(domain: str) -> bool:
    """Whether ``domain`` (the exact part after the "@") may sign up. A "*" in the allowed list
    (the testing-only SIGNUP_EMAIL_ALLOWED_DOMAINS setting) allows any domain."""
    allowed = allowed_email_domains()
    return "*" in allowed or domain in allowed


def next_campus_id() -> int:
    """Hand out the next Campus Compass ID and advance the counter.

    Runs in its own ``atomic`` block (a savepoint inside the caller's transaction) because
    ``select_for_update`` needs one; the row lock is held until the outermost transaction ends, so
    a sign-up holds the number it took until its user row is committed.
    """
    with transaction.atomic():
        counter, _ = CampusIdCounter.objects.select_for_update().get_or_create(pk=1)
        value = counter.next_value
        counter.next_value = value + 1
        counter.save(update_fields=["next_value"])
    return value


def create_profile_for(user, *, email_verified: bool = True) -> ProfileDetails:
    """``user``'s ``ProfileDetails``, created with the next Campus Compass ID if missing.

    Accounts that were not made through sign-up (seed, admin, ``createsuperuser``) count as
    verified. Idempotent: a second call returns the same row.
    """
    existing = ProfileDetails.objects.filter(user=user).first()
    if existing is None:
        with transaction.atomic():
            existing, _ = ProfileDetails.objects.get_or_create(
                user=user,
                defaults={"campus_id": next_campus_id(), "email_verified": email_verified},
            )
    if existing.campus_id is None:
        # A row built without a number (an old lazy row); give it one now.
        existing.campus_id = next_campus_id()
        existing.save(update_fields=["campus_id"])
    return existing


def profile_for(user) -> ProfileDetails:
    """Fallback for code that needs the row: the hook normally created it already."""
    return create_profile_for(user)


def create_student(*, first_name, last_name, middle_name, username, email, password):
    """Create a sign-up account: the ``User`` (email lowercased, password hashed), its
    ``ProfileDetails`` with the next Campus Compass ID and ``email_verified=False``, in one
    transaction. Returns the ``User``.

    The database's case-insensitive unique indexes decide a race: an ``IntegrityError`` on the
    username or email becomes a ``ValidationError`` the form shows. Any other ``IntegrityError``
    (a Campus Compass ID clash, which the counter lock should make impossible) becomes the
    "busy, try again" message, never a 500.
    """
    User = get_user_model()
    try:
        with transaction.atomic():
            user = User.objects.create_user(
                username, email.lower(), password, first_name=first_name, last_name=last_name
            )
            # The post_save hook already made the row; sign-ups are the one unverified case.
            details = create_profile_for(user)
            details.middle_name = middle_name
            details.email_verified = False
            details.save(update_fields=["middle_name", "email_verified"])
            return user
    except IntegrityError as error:
        message = str(error)
        if "auth_user_email_lower_uniq" in message:
            raise ValidationError(EMAIL_TAKEN) from error
        if "username" in message:
            raise ValidationError(USERNAME_TAKEN) from error
        raise ValidationError(SIGNUP_BUSY) from error


def email_flag_confirmed(user) -> bool:
    """Whether ``user``'s address is confirmed in the database, whatever ``EMAIL_VERIFICATION_REQUIRED``
    says. Read-only. An account with no ``ProfileDetails`` row yet (made by the seed, the admin or
    ``createsuperuser`` before the hook existed) counts as confirmed, like the rest of those."""
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    flags = ProfileDetails.objects.filter(user=user).values_list("email_verified", flat=True)
    return all(flags)


def email_is_confirmed(user) -> bool:
    """Whether ``user`` is treated as confirmed: really confirmed, or confirmation is switched off
    (``EMAIL_VERIFICATION_REQUIRED=false``), when nobody is held back. The gates, the banner and the
    "no event emails until confirmed" rule use this; the confirmation pages and links use
    ``email_flag_confirmed`` so they keep working when it is off. Read-only; a signed-in student's
    pages call it, so a visitor is never confirmed."""
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    return not settings.EMAIL_VERIFICATION_REQUIRED or email_flag_confirmed(user)


def mark_email_confirmed(user, *, email=None) -> None:
    """Record that ``user`` has confirmed their address, first changing it to ``email`` (lowercased)
    when a new one is given."""
    with transaction.atomic():
        if email is not None and user.email.lower() != email.lower():
            user.email = email.lower()
            user.save(update_fields=["email"])
        details = profile_for(user)
        if not details.email_verified:
            details.email_verified = True
            details.save(update_fields=["email_verified"])


# The banner under the top bar reads this session flag, so it costs no query on a page. It is set when
# someone signs in (account_signals) and corrected whenever this session learns the real answer; a
# session that is stale (confirmed in another browser) shows the banner until its "Resend" says "already
# confirmed" or it signs in again. The checks that block posting, registering and joining never use it.
BANNER_SESSION_KEY = "email_unconfirmed"


def remember_email_state(request, user=None) -> bool:
    """Store in ``request``'s session whether ``user`` (default: the signed-in user) still has to
    confirm their email, and return that."""
    user = user or request.user
    # The real state, not the switch: if confirmation is turned back on, the banner must be right.
    unconfirmed = not email_flag_confirmed(user)
    request.session[BANNER_SESSION_KEY] = unconfirmed
    return unconfirmed


def banner_address(request) -> str:
    """The address to ask a signed-in student to confirm, or "" (confirmed, or not signed in)."""
    if not request.user.is_authenticated or not settings.EMAIL_VERIFICATION_REQUIRED:
        return ""
    unconfirmed = request.session.get(BANNER_SESSION_KEY)
    if unconfirmed is None:
        unconfirmed = remember_email_state(request)
    return (request.user.email or "your address") if unconfirmed else ""

"""Self-service accounts and the Campus Compass ID (Phase 19h).

Built on Django's own ``User`` and auth; the extra per-user fields live on ``ProfileDetails``
(Phase 19f). Every user gets a ``ProfileDetails`` row the moment the user is saved (a ``post_save``
hook, so sign-up, the admin, ``createsuperuser`` and the seed all behave the same); the lazy
get-or-create in ``profile_for`` is only a fallback for rows that predate the hook.

The Campus Compass ID is a number this app hands out from 100001 upwards. It is **not** a UNCC
49er ID and proves nothing about who someone is (master plan section 6). It is read from a single
counter row locked with ``select_for_update``, so simultaneous sign-ups take turns and never read
the same value; the unique constraint on ``campus_id`` is the final guard.

No email is sent by anything here (master plan section 7). New sign-ups are stored with
``email_verified=False`` and nothing reads it.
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

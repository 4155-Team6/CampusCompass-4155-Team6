"""Self-service accounts and the Campus Compass ID (Phase 19h-1, Group B).

Built on Django's own ``User`` and auth (no custom user model, no
``AUTH_USER_MODEL`` swap); the extra per-user fields live on
``UserAccount``. Coordination A-3 in
docs/pipeline/group-b/17-phase19-remaining-plan.md.

The Campus Compass ID is a number this app hands out, from 100001 upwards.
It is **not** a UNCC 49er ID and proves nothing about who someone is:
student-ID verification is out of scope (master plan §6). It is allocated
inside the transaction that creates the account as ``max(campus_id) + 1``
under ``select_for_update``; the unique constraint is the final guard, and
an ``IntegrityError`` on it is retried once (P19 19h, plan J-29). On SQLite
``select_for_update`` is a no-op, so the retry is what protects a race there.

No email is sent by anything here: email of any kind is out of scope (master
plan §7), so the verification and password-reset steps (19h-2) are not built.
New accounts are stored with ``email_verified=False`` and nothing reads it.
"""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from .models import UserAccount

CAMPUS_ID_START = 100001
DEFAULT_EMAIL_DOMAINS = ("charlotte.edu", "uncc.edu")
USERNAME_TAKEN = "That username is taken."


def allowed_email_domains() -> tuple:
    """The sign-up email domains: ``settings.CAMPUS_EMAIL_DOMAINS`` when set
    (read on every call, so ``override_settings`` works), otherwise
    charlotte.edu and uncc.edu. Lowercase, without the "@"."""
    domains = getattr(settings, "CAMPUS_EMAIL_DOMAINS", DEFAULT_EMAIL_DOMAINS)
    return tuple(domain.lower().lstrip("@") for domain in domains)


def allocate_campus_id() -> int:
    """The next free Campus Compass ID. Call it inside ``transaction.atomic()``
    and save the row in the same transaction: on databases that support it,
    the highest row stays locked until then."""
    last = UserAccount.objects.select_for_update().order_by("-campus_id").first()
    if last is None:
        return CAMPUS_ID_START
    return max(CAMPUS_ID_START, last.campus_id + 1)


def _is_campus_id_clash(error: IntegrityError) -> bool:
    return "campus_id" in str(error)


def account_for(user) -> UserAccount:
    """``user``'s ``UserAccount``, created on first use with the next Campus
    Compass ID for accounts that were not made through sign-up (the seed,
    the admin, ``createsuperuser``). Those predate sign-up, so they count as
    verified (plan J-28). Idempotent: a second call returns the same row.
    Retries once when another request took the same ID first."""
    existing = UserAccount.objects.filter(user=user).first()
    if existing is not None:
        return existing
    for attempt in range(2):
        try:
            with transaction.atomic():
                return UserAccount.objects.create(
                    user=user, campus_id=allocate_campus_id(), email_verified=True
                )
        except IntegrityError as error:
            existing = UserAccount.objects.filter(user=user).first()
            if existing is not None:
                # Another request created this user's row in the meantime.
                return existing
            if attempt or not _is_campus_id_clash(error):
                raise
    raise AssertionError("unreachable")  # pragma: no cover


def create_student(*, first_name, last_name, middle_name, username, email, password):
    """Create a sign-up account: a ``User`` (email lowercased, password
    hashed by Django) plus its ``UserAccount`` with the next Campus Compass
    ID, in one transaction. Returns the ``User``.

    A clash on ``campus_id`` (two sign-ups at once) is retried once. Any
    other ``IntegrityError`` means the username was taken between the
    form's check and the insert, and becomes ``ValidationError("That
    username is taken.")``.
    """
    User = get_user_model()
    for attempt in range(2):
        try:
            with transaction.atomic():
                user = User.objects.create_user(
                    username,
                    email.lower(),
                    password,
                    first_name=first_name,
                    last_name=last_name,
                )
                UserAccount.objects.create(
                    user=user,
                    campus_id=allocate_campus_id(),
                    middle_name=middle_name,
                    email_verified=False,
                )
                return user
        except IntegrityError as error:
            if not _is_campus_id_clash(error):
                raise ValidationError(USERNAME_TAKEN) from error
            if attempt:
                raise
    raise AssertionError("unreachable")  # pragma: no cover

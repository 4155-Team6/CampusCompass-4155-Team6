"""Suspending and restoring accounts (task 12, docs/redesign/Account-Banned.dc.html).

``AccountBan`` rows are made in the admin. Starting one (``after_ban``) signs the student out of every
open session and emails them a notice; lifting one (``lift_ban``) restores sign-in at once. The check
at sign-in is in ``StudentLoginView.form_valid``: it runs only after the password has been verified,
so a stranger cannot learn who is suspended, and a wrong password still just says "incorrect".

Not done here: cancelling a suspended student's hosted events or moving a president through
succession (the board's "What happens to their content"); their tips, votes and events stay as they
are until an administrator acts on them. The one exception is a study session held in a room: its
host is treated as leaving, so the next member takes over (``rooms.host_leaves``).
"""

import logging

from django.conf import settings
from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.utils import timezone

from . import suspension_notices
from .emailing import send_app_email
from .models import AccountBan

logger = logging.getLogger(__name__)

SUBJECT = "Your Campus Compass account was suspended"


def active_ban(user):
    """The ban that is in force for ``user``, or None."""
    if user is None or user.pk is None:
        return None
    return AccountBan.objects.filter(user=user, lifted_at__isnull=True).first()


# Every request from a signed-in student asks "is this account suspended?", so the answer is the set
# of suspended user ids, kept in this process's cache for a short time. That is no database query per
# request: one query per process every BANNED_IDS_SECONDS, and none at all for a visitor. Creating,
# lifting or deleting a ban clears it in the process that did so; another gunicorn worker catches up
# within the window. (``ban_user`` also ends the student's sessions at once, so the window only
# matters for a ban made some other way.)
BANNED_IDS_KEY = "cc-suspended-user-ids"
BANNED_IDS_SECONDS = 30


def suspended_user_ids() -> frozenset:
    ids = cache.get(BANNED_IDS_KEY)
    if ids is None:
        ids = frozenset(
            AccountBan.objects.filter(lifted_at__isnull=True).values_list("user_id", flat=True)
        )
        cache.set(BANNED_IDS_KEY, ids, BANNED_IDS_SECONDS)
    return ids


def is_suspended(user) -> bool:
    """Whether ``user`` is suspended, from the short-lived cache (see above)."""
    return user is not None and user.pk in suspended_user_ids()


@receiver([post_save, post_delete], sender=AccountBan)
def _forget_suspended_ids(sender, **kwargs):
    cache.delete(BANNED_IDS_KEY)


def end_sessions(user) -> int:
    """Delete every open session that belongs to ``user``; returns how many. Sessions hold the user's
    id inside, so each unexpired one is read and compared."""
    ended = 0
    for session in Session.objects.filter(expire_date__gt=timezone.now()).iterator():
        if str(session.get_decoded().get("_auth_user_id")) == str(user.pk):
            session.delete()
            ended += 1
    return ended


def after_ban(ban) -> None:
    """What starting a ban does: sign the student out everywhere and email them the notice. A failed
    email is recorded in the Outbox and never undoes the ban."""
    end_sessions(ban.user)
    send_app_email(
        "account_notice",
        ban.user.email,
        SUBJECT,
        "email/account_suspended.html",
        {
            "banned_on": timezone.localtime(ban.banned_at).strftime("%b %-d, %Y"),
            "reason": ban.reason.strip(),
            "support_email": settings.SUPPORT_EMAIL,
        },
        user=ban.user,
    )
    # The club's other leaders are told after the suspension is in force; this never raises.
    suspension_notices.notify_suspended(ban.user)
    _release_hosted_rooms(ban.user)


def _release_hosted_rooms(user) -> None:
    """A suspended student cannot host: their upcoming room sessions pass to the next member (or
    free the room). Unsuspending does not restore the hosting. Never fails the ban; logged."""
    from . import rooms  # rooms imports this module, so the import waits until it is needed

    try:
        rooms.release_hosted_rooms(user)
    except Exception:
        logger.exception("Could not hand over room sessions hosted by suspended user %s", user.pk)


def ban_user(user, *, by, reason="") -> AccountBan:
    """Suspend ``user`` (the admin does the same through its form): record it, end their sessions,
    email them. Returns the ban."""
    ban = AccountBan.objects.create(user=user, banned_by=by, reason=reason.strip())
    after_ban(ban)
    return ban


def lift_ban(ban, *, by) -> None:
    """End ``ban``: sign-in works again straight away. Lifting a ban that is already lifted does nothing
    (so the club leaders are told "back" once, even if two administrators press the button at once).
    """
    now = timezone.now()
    lifted = AccountBan.objects.filter(pk=ban.pk, lifted_at__isnull=True).update(
        lifted_at=now, lifted_by=by
    )
    if not lifted:
        return
    ban.lifted_at, ban.lifted_by = now, by
    cache.delete(BANNED_IDS_KEY)  # update() sends no save signal
    suspension_notices.notify_restored(ban.user)

"""Suspending and restoring accounts (task 12, docs/redesign/Account-Banned.dc.html).

``AccountBan`` rows are made in the admin. Starting one (``after_ban``) signs the student out of every
open session and emails them a notice; lifting one (``lift_ban``) restores sign-in at once. The check
at sign-in is in ``StudentLoginView.form_valid``: it runs only after the password has been verified,
so a stranger cannot learn who is suspended, and a wrong password still just says "incorrect".

Not done here: cancelling a suspended student's hosted events or moving a president through
succession (the board's "What happens to their content"); their tips, votes and events stay as they
are until an administrator acts on them.
"""

from django.conf import settings
from django.contrib.sessions.models import Session
from django.utils import timezone

from .emailing import send_app_email
from .models import AccountBan

SUBJECT = "Your Campus Compass account was suspended"


def active_ban(user):
    """The ban that is in force for ``user``, or None."""
    if user is None or user.pk is None:
        return None
    return AccountBan.objects.filter(user=user, lifted_at__isnull=True).first()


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


def ban_user(user, *, by, reason="") -> AccountBan:
    """Suspend ``user`` (the admin does the same through its form): record it, end their sessions,
    email them. Returns the ban."""
    ban = AccountBan.objects.create(user=user, banned_by=by, reason=reason.strip())
    after_ban(ban)
    return ban


def lift_ban(ban, *, by) -> None:
    """End ``ban``: sign-in works again straight away. Lifting a ban that is already lifted does nothing."""
    if ban.lifted_at is None:
        ban.lifted_at = timezone.now()
        ban.lifted_by = by
        ban.save(update_fields=["lifted_at", "lifted_by"])

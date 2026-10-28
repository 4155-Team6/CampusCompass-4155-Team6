"""Club invitations: an officer invites a student, the student accepts or declines.

Replaces "Add member" adding people without asking. It follows the study-room invites: the person is
notified in the app (the notification opens the club page, which shows Accept / Decline) and by
email (kind ``club_invite``), and nothing changes about their membership until they answer.
Accepting makes the membership through ``clubs.add_member`` so the same rules apply.

An invite works for ``INVITE_DAYS`` days; after that it is treated as expired (``is_expired``) and
cannot be accepted. Nothing sweeps expired rows: they are closed as cancelled when the same student is
invited again, and ``pending_for_club`` / ``pending_for_user`` simply leave them out.
"""

from dataclasses import dataclass
from datetime import timedelta

from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from . import event_emails
from .accounts import email_is_confirmed
from .bans import active_ban
from .clubs import (
    ALREADY_A_MEMBER,
    CANNOT_MANAGE_MEMBERS,
    NOT_ACCEPTING_MEMBERS,
    add_member,
    approve_join_request,
    user_has_club_permission,
)
from .models import Club, ClubInvite, ClubMembership
from .notifications import notify

INVITE_DAYS = 14
# Invites an officer can send per hour (requests that pass the checks); a cache counter like the
# sign-in and sign-up limits in auth_rate_limit, but per officer rather than per address.
INVITES_PER_HOUR = 20
INVITE_WINDOW_SECONDS = 60 * 60

CANNOT_INVITE_SELF = "You are already part of your own club."
ALREADY_INVITED = "That student already has a pending invite to this club."
INVITE_LIMIT = "You have sent a lot of invites in the last hour. Please try again later."
INVITE_EXPIRED = "This invite has expired. Ask an officer to send you a new one."
INVITE_NOT_FOUND = "That invite is no longer open."
NOT_YOUR_INVITE = "That invite is not for you."
INVITE_NOT_VALID_ANY_MORE = (
    "The officer who invited you can no longer add members, so this invite is no longer valid. "
    "Ask an officer to send you a new one."
)
SUSPENDED_CANNOT_JOIN = "Your account is suspended, so you cannot join a club right now."
UNCONFIRMED_CANNOT_JOIN = (
    "Confirm your email first, then accept the invite. You can ask for a new confirmation link "
    "from the banner at the top of the page."
)
HAS_REQUEST_APPROVE_IT = (
    "That student already asked to join. Approve their request under Join requests."
)


@dataclass
class InviteResult:
    """What inviting did: ``invited`` (a pending invite was made) or ``approved_request`` (the
    student had already asked to join, so the request was approved instead)."""

    outcome: str
    invite: ClubInvite | None = None


def is_expired(invite: ClubInvite, now=None) -> bool:
    """Whether a pending ``invite`` is older than ``INVITE_DAYS``."""
    return invite.status == ClubInvite.Status.PENDING and invite.created_at + timedelta(
        days=INVITE_DAYS
    ) <= (now or timezone.now())


def _unexpired_pending(now):
    return ClubInvite.objects.filter(
        status=ClubInvite.Status.PENDING,
        created_at__gt=now - timedelta(days=INVITE_DAYS),
    )


def pending_for_club(club: Club, *, query="", now=None):
    """The club's open (pending, not expired) invites, newest first, optionally narrowed by a name or
    username search."""
    rows = _unexpired_pending(now or timezone.now()).filter(club=club)
    rows = rows.select_related("invited_user", "invited_by")
    needle = " ".join((query or "").split())
    if needle:
        rows = rows.filter(
            Q(invited_user__username__icontains=needle)
            | Q(invited_user__first_name__icontains=needle)
            | Q(invited_user__last_name__icontains=needle)
        )
    return rows


def pending_for_user(user, club: Club, now=None):
    """``user``'s open invite to ``club`` or None."""
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    return (
        _unexpired_pending(now or timezone.now())
        .filter(club=club, invited_user=user)
        .select_related("invited_by")
        .first()
    )


def _rate_key(actor) -> str:
    return f"cc-club-invite:{actor.pk}"


def _take_rate_slot(actor) -> None:
    """Count one invite against ``actor``'s hourly limit, or refuse if they are at it."""
    key = _rate_key(actor)
    if cache.get(key, 0) >= INVITES_PER_HOUR:
        raise ValidationError(INVITE_LIMIT)
    cache.add(key, 0, timeout=INVITE_WINDOW_SECONDS)
    try:
        cache.incr(key)
    except ValueError:  # expired between add() and incr(): start a new window
        cache.set(key, 1, timeout=INVITE_WINDOW_SECONDS)


def invite_member(*, actor, club: Club, user) -> InviteResult:
    """An officer with ``can_manage_members`` invites ``user`` to ``club``.

    Refuses an unapproved club, yourself, someone who is already a member, and someone with a
    pending invite. A student with a pending join request is approved instead (the officer is told).
    """
    if club.status != Club.Status.APPROVED:
        raise ValidationError(NOT_ACCEPTING_MEMBERS)
    if not user_has_club_permission(actor, club, "can_manage_members"):
        raise ValidationError(CANNOT_MANAGE_MEMBERS)
    if user.pk == actor.pk:
        raise ValidationError(CANNOT_INVITE_SELF)

    membership = ClubMembership.objects.filter(user=user, club=club).first()
    if membership is not None and membership.status == ClubMembership.Status.ACTIVE:
        raise ValidationError(ALREADY_A_MEMBER)
    if membership is not None and membership.status == ClubMembership.Status.REQUESTED:
        if not user_has_club_permission(actor, club, "can_approve_members"):
            raise ValidationError(HAS_REQUEST_APPROVE_IT)
        approve_join_request(actor=actor, club=club, user=user)
        # Their own request outranks an invite, so one that was waiting is closed.
        ClubInvite.objects.filter(
            club=club, invited_user=user, status=ClubInvite.Status.PENDING
        ).update(status=ClubInvite.Status.CANCELLED, responded_at=timezone.now())
        return InviteResult("approved_request")

    now = timezone.now()
    if pending_for_user(user, club, now) is not None:
        raise ValidationError(ALREADY_INVITED)
    _take_rate_slot(actor)
    try:
        with transaction.atomic():
            # An expired invite still holds the "one pending" slot until it is closed.
            ClubInvite.objects.filter(
                club=club,
                invited_user=user,
                status=ClubInvite.Status.PENDING,
                created_at__lte=now - timedelta(days=INVITE_DAYS),
            ).update(status=ClubInvite.Status.CANCELLED, responded_at=now)
            invite = ClubInvite.objects.create(club=club, invited_user=user, invited_by=actor)
    except IntegrityError:
        # Two officers invited the same student at once; the other one won.
        raise ValidationError(ALREADY_INVITED) from None
    notify(
        user=user,
        type="club_invite",
        message=f"{actor.username} invited you to join {club.name}.",
        link_url=reverse("club_detail", args=[club.pk]),
    )
    event_emails.notify_club_invite(invite)
    return InviteResult("invited", invite)


def _lock_open_invite(invite_id: int, user) -> ClubInvite:
    """The invite ``invite_id`` for ``user``, locked, if it is still open; raises otherwise."""
    invite = (
        ClubInvite.objects.select_for_update().select_related("club").filter(pk=invite_id).first()
    )
    if invite is None:
        raise ValidationError(INVITE_NOT_FOUND)
    if invite.invited_user_id != user.pk:
        raise ValidationError(NOT_YOUR_INVITE)
    if invite.status != ClubInvite.Status.PENDING:
        raise ValidationError(INVITE_NOT_FOUND)
    return invite


def _tell_inviter(invite: ClubInvite, user, verb: str) -> None:
    if invite.invited_by_id is None:
        return
    notify(
        user=invite.invited_by,
        type="club_invite_answer",
        message=f"{user.username} {verb} your invite to {invite.club.name}.",
        link_url=reverse("club_detail", args=[invite.club_id]),
    )


def _close(invite: ClubInvite, status: str) -> None:
    invite.status = status
    invite.responded_at = timezone.now()
    invite.save(update_fields=["status", "responded_at"])


def accept_invite(*, user, invite_id: int) -> ClubMembership:
    """``user`` accepts their invite and becomes a member through ``clubs.add_member``.

    Refused (with the reason, and the invite left open) for an expired invite, a suspended account,
    an unconfirmed email while confirmation is required, and a club that is no longer open. If the
    officer who sent it can no longer add members, the invite is closed and the student is told to
    ask again. Someone who became a member in the meantime just has the invite closed.
    """
    with transaction.atomic():
        invite = _lock_open_invite(invite_id, user)
        if is_expired(invite):
            raise ValidationError(INVITE_EXPIRED)
        if active_ban(user) is not None:
            raise ValidationError(SUSPENDED_CANNOT_JOIN)
        if not email_is_confirmed(user):
            raise ValidationError(UNCONFIRMED_CANNOT_JOIN)
        # With the officer's account gone nobody can vouch for the invite, so it is just closed.
        if invite.invited_by_id is not None:
            try:
                membership = add_member(actor=invite.invited_by, club=invite.club, user=user)
            except ValidationError as error:
                # Every refusal add_member raises comes before it writes, so the transaction is sound.
                if ALREADY_A_MEMBER in error.messages:
                    _close(invite, ClubInvite.Status.CANCELLED)
                    return ClubMembership.objects.get(user=user, club=invite.club)
                if CANNOT_MANAGE_MEMBERS not in error.messages:
                    raise  # e.g. the club is no longer open: the message says so, the invite stays
            else:
                _close(invite, ClubInvite.Status.ACCEPTED)
                _tell_inviter(invite, user, "accepted")
                return membership
        _close(invite, ClubInvite.Status.CANCELLED)
    # Raised after the block, so closing the invite is not rolled back along with the error.
    raise ValidationError(INVITE_NOT_VALID_ANY_MORE)


def decline_invite(*, user, invite_id: int) -> ClubInvite:
    """``user`` declines their invite; it is closed and the officer is told."""
    with transaction.atomic():
        invite = _lock_open_invite(invite_id, user)
        _close(invite, ClubInvite.Status.DECLINED)
        _tell_inviter(invite, user, "declined")
        return invite


def cancel_invite(*, actor, club: Club, invite_id: int) -> ClubInvite:
    """An officer with ``can_manage_members`` withdraws a pending invite."""
    if not user_has_club_permission(actor, club, "can_manage_members"):
        raise ValidationError(CANNOT_MANAGE_MEMBERS)
    with transaction.atomic():
        invite = (
            ClubInvite.objects.select_for_update()
            .filter(pk=invite_id, club=club, status=ClubInvite.Status.PENDING)
            .first()
        )
        if invite is None:
            raise ValidationError(INVITE_NOT_FOUND)
        _close(invite, ClubInvite.Status.CANCELLED)
        return invite

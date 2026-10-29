"""Telling a club's other leaders when one of them is suspended, and when they are back.

A suspended president or officer cannot act for the club, so the club's remaining leaders are told
(an in-app notification and an email of kind ``club_leader_suspended``) and can ask an administrator
to update the role. Only notices: nothing here changes a role, cancels an event or touches club data.

What a notice says is the student's name and the club, never the reason, the date or who suspended
them: the people who read it only need to know somebody has to cover. "Leader" means an active
member whose role has a rank below 5 (the president, vice president, officers and any other title the
club gave one), the same line the club page draws between officers and members.

Starting or lifting a suspension must never fail because of a notice, so every step here is guarded:
a failure is logged with its traceback and the suspension carries on.
"""

import logging

from django.urls import reverse

from . import event_emails
from .models import Club, ClubMembership
from .notifications import notify

logger = logging.getLogger(__name__)

LEADER_RANK_BELOW = 5  # ranks 1 to 4 are leaders; 5 is a plain member
NOTIFICATION_TYPE = "club_leader_suspended"
RESTORED_TYPE = "club_leader_restored"


def display_name(user) -> str:
    return user.get_full_name() or user.username


def leader_memberships(user):
    """``user``'s leadership roles: active memberships with a leader's rank in approved clubs."""
    return ClubMembership.objects.filter(
        user=user,
        status=ClubMembership.Status.ACTIVE,
        role__rank__lt=LEADER_RANK_BELOW,
        club__status=Club.Status.APPROVED,
    ).select_related("club", "role")


def other_leaders(club, user):
    """The active leaders of ``club`` other than ``user`` (people who can still sign in)."""
    return list(
        ClubMembership.objects.filter(
            club=club,
            status=ClubMembership.Status.ACTIVE,
            role__rank__lt=LEADER_RANK_BELOW,
            user__is_active=True,
        )
        .exclude(user=user)
        .select_related("user")
        .order_by("role__rank", "user__username")
    )


def suspended_text(name, club) -> str:
    return (
        f"{name}'s account has been suspended, so they can't act for {club.name} right now. "
        "A club officer can ask an admin to update the role if needed."
    )


def restored_text(name, club) -> str:
    return f"{name} is back: their account is active again, so they can act for {club.name} again."


def _tell(user, club, suspended, restored: bool) -> None:
    """Notify and email ``user`` about ``suspended`` (the student), for ``club``."""
    name = display_name(suspended)
    message = restored_text(name, club) if restored else suspended_text(name, club)
    link = reverse("club_detail", args=[club.pk])
    notify(
        user=user,
        type=RESTORED_TYPE if restored else NOTIFICATION_TYPE,
        message=message,
        link_url=link,
    )
    event_emails.notify_club_leader_change(club, user, suspended, restored=restored)


def _notify_leaders(suspended, restored: bool) -> int:
    """Send the notice to the other leaders of every club ``suspended`` leads; returns how many were
    told. A club where they are the only leader tells nobody. One failing recipient does not stop
    the rest."""
    told = 0
    for membership in leader_memberships(suspended):
        for leader in other_leaders(membership.club, suspended):
            try:
                _tell(leader.user, membership.club, suspended, restored)
                told += 1
            except Exception:
                logger.exception(
                    "Could not tell %s that %s was %s for %s.",
                    leader.user_id,
                    suspended.pk,
                    "restored" if restored else "suspended",
                    membership.club_id,
                )
    return told


def notify_suspended(user) -> int:
    """Tell the other leaders of the clubs ``user`` leads that ``user`` is suspended. Never raises."""
    try:
        return _notify_leaders(user, restored=False)
    except Exception:
        logger.exception("Could not tell club leaders that %s was suspended.", user.pk)
        return 0


def notify_restored(user) -> int:
    """Tell the same people that ``user`` is back. Never raises."""
    try:
        return _notify_leaders(user, restored=True)
    except Exception:
        logger.exception("Could not tell club leaders that %s is back.", user.pk)
        return 0


def suspended_leaders(club, suspended_ids):
    """The Manage tab's note: ``[(name, role title), ...]`` for the club's leaders whose id is in
    ``suspended_ids``. One query, and none at all when nobody is suspended."""
    if not suspended_ids:
        return []
    rows = (
        ClubMembership.objects.filter(
            club=club,
            status=ClubMembership.Status.ACTIVE,
            role__rank__lt=LEADER_RANK_BELOW,
            user_id__in=list(suspended_ids),
        )
        .select_related("user", "role")
        .order_by("role__rank", "user__username")
    )
    return [(display_name(row.user), row.role.title) for row in rows]

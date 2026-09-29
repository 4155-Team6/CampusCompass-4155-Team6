"""Club registration, approval, roles, and permission helpers.

Group B (Phase 7 Task 11) gates the event creation form with:

    from resources.clubs import user_can_post_events

    if not user_can_post_events(request.user, club):
        # hide or refuse the form

Roles are a fixed set per club. Clubs do not invent titles.
"""

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from resources.models import Club, ClubMembership, ClubRole
from resources.rate_limit import assert_can_submit

# Rank 1 president, 2 vice president, 3 officer, 4 treasurer, 5 plain member.
DEFAULT_CLUB_ROLES = (
    {
        "title": "President",
        "rank": 1,
        "can_post_events": True,
        "can_edit_club_info": True,
        "can_manage_members": True,
        "can_approve_members": True,
    },
    {
        "title": "Vice President",
        "rank": 2,
        "can_post_events": True,
        "can_edit_club_info": True,
        "can_manage_members": True,
        "can_approve_members": True,
    },
    {
        "title": "Officer",
        "rank": 3,
        "can_post_events": True,
        "can_edit_club_info": False,
        "can_manage_members": False,
        "can_approve_members": False,
    },
    {
        "title": "Treasurer",
        "rank": 4,
        "can_post_events": False,
        "can_edit_club_info": True,
        "can_manage_members": False,
        "can_approve_members": False,
    },
    {
        "title": "Member",
        "rank": 5,
        "can_post_events": False,
        "can_edit_club_info": False,
        "can_manage_members": False,
        "can_approve_members": False,
    },
)

DUPLICATE_CLUB_NAME_MESSAGE = "A club with this name already exists."


def seed_default_roles(club: Club) -> None:
    """Create the fixed role set for a club. Idempotent on re-run."""
    for spec in DEFAULT_CLUB_ROLES:
        ClubRole.objects.get_or_create(
            club=club,
            rank=spec["rank"],
            defaults={
                "title": spec["title"],
                "can_post_events": spec["can_post_events"],
                "can_edit_club_info": spec["can_edit_club_info"],
                "can_manage_members": spec["can_manage_members"],
                "can_approve_members": spec["can_approve_members"],
            },
        )


def ensure_president(club: Club) -> ClubMembership | None:
    """Make the submitter an active rank-1 president. No-op without submitted_by."""
    if club.submitted_by_id is None:
        return None
    seed_default_roles(club)
    president_role = club.roles.get(rank=1)
    membership, _created = ClubMembership.objects.get_or_create(
        user=club.submitted_by,
        club=club,
        defaults={
            "role": president_role,
            "status": ClubMembership.Status.ACTIVE,
        },
    )
    if membership.role_id != president_role.id or membership.status != ClubMembership.Status.ACTIVE:
        membership.role = president_role
        membership.status = ClubMembership.Status.ACTIVE
        membership.save()
    return membership


@transaction.atomic
def register_club(*, user, name: str) -> Club:
    """Create a pending, hidden club. Duplicate names create no row.

    The existence check above races with a concurrent insert of the same
    name (e.g. a double-clicked submit button): both requests can pass it
    before either has inserted. ``club.save()`` runs in its own savepoint so
    that when the database's case-insensitive unique constraint rejects the
    loser, only that savepoint rolls back — not the whole transaction — and
    the loser gets the same friendly duplicate-name error as the normal
    path, instead of an unhandled ``IntegrityError``.
    """
    name = name.strip()
    if Club.objects.filter(name__iexact=name).exists():
        raise ValidationError({"name": DUPLICATE_CLUB_NAME_MESSAGE})
    assert_can_submit(user)
    club = Club(name=name, status=Club.Status.PENDING, submitted_by=user)
    try:
        with transaction.atomic():
            club.save()
    except IntegrityError as error:
        raise ValidationError({"name": DUPLICATE_CLUB_NAME_MESSAGE}) from error
    seed_default_roles(club)
    ensure_president(club)
    return club


def approve_club(club: Club, *, approved_by) -> Club:
    """Make the club visible and assign the submitter as rank-1 president."""
    club.status = Club.Status.APPROVED
    club.approved_by = approved_by
    club.rejection_reason = ""
    club.save()
    ensure_president(club)
    return club


def reject_club(club: Club, *, reason: str) -> Club:
    """Keep the club hidden and store why. A blank reason is refused."""
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError({"rejection_reason": "A reason is required when rejecting a club."})
    club.status = Club.Status.REJECTED
    club.rejection_reason = reason
    club.save()
    return club


def user_can_post_events(user, club: Club) -> bool:
    """True when ``user`` has an active membership on ``club`` whose role
    has ``can_post_events``. Group B should call this to gate event forms.
    """
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    membership = (
        ClubMembership.objects.filter(
            user=user,
            club=club,
            status=ClubMembership.Status.ACTIVE,
        )
        .select_related("role")
        .first()
    )
    return bool(membership and membership.role and membership.role.can_post_events)

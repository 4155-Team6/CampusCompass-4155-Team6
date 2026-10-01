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


NOT_ACCEPTING_MEMBERS = "This club is not accepting members yet."
ALREADY_A_MEMBER = "That student is already a member of this club."
ALREADY_REQUESTED = "You already have a pending request to join this club."
CANNOT_APPROVE_MEMBERS = "You cannot approve join requests for this club."
CANNOT_MANAGE_MEMBERS = "You cannot manage members for this club."
PRESIDENT_MUST_TRANSFER = (
    "The president must transfer ownership before leaving. That is a later task."
)
CANNOT_REMOVE_PRESIDENT = "The president cannot be removed this way. Transfer ownership first."
NOT_A_MEMBER = "You are not a member of this club, or have no pending request."
NO_PENDING_REQUEST = "That student does not have a pending join request."
USER_NOT_IN_CLUB = "That student is not in this club."


def _active_membership(user, club: Club) -> ClubMembership | None:
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    return (
        ClubMembership.objects.filter(
            user=user,
            club=club,
            status=ClubMembership.Status.ACTIVE,
        )
        .select_related("role")
        .first()
    )


def _role_has_flag(membership: ClubMembership | None, flag: str) -> bool:
    return bool(membership and membership.role and getattr(membership.role, flag, False))


def _anyone_holds_flag(club: Club, flag: str) -> bool:
    lookup = {f"role__{flag}": True}
    return ClubMembership.objects.filter(
        club=club,
        status=ClubMembership.Status.ACTIVE,
        role__isnull=False,
        **lookup,
    ).exists()


def user_has_club_permission(user, club: Club, flag: str) -> bool:
    """True if the user's active role has ``flag``.

    For ``can_approve_members`` and ``can_manage_members``, if nobody in the
    club currently holds the flag, the rank-1 president may still act — the
    plan's "until someone else has that permission, the president approves."
    """
    membership = _active_membership(user, club)
    if _role_has_flag(membership, flag):
        return True
    if flag in {"can_approve_members", "can_manage_members"}:
        if (
            membership
            and membership.role
            and membership.role.rank == 1
            and not _anyone_holds_flag(club, flag)
        ):
            return True
    return False


def _require_approved(club: Club) -> None:
    if club.status != Club.Status.APPROVED:
        raise ValidationError(NOT_ACCEPTING_MEMBERS)


def _plain_member_role(club: Club) -> ClubRole:
    seed_default_roles(club)
    return club.roles.get(rank=5)


def request_to_join(*, user, club: Club) -> ClubMembership:
    """Student join request. Reuses a removed row instead of inserting a duplicate.

    The existence check races with a concurrent request for the same
    (user, club) pair — two near-simultaneous requests (e.g. a double-tapped
    button) can both pass it before either has inserted. The create() runs
    in its own savepoint so a losing IntegrityError against the unique
    (user, club) constraint rolls back only that savepoint, not the caller's
    transaction, and falls through to the same handling an already-existing
    row gets, instead of an unhandled 500.
    """
    _require_approved(club)
    existing = ClubMembership.objects.filter(user=user, club=club).first()
    if existing is None:
        try:
            with transaction.atomic():
                return ClubMembership.objects.create(
                    user=user,
                    club=club,
                    role=None,
                    status=ClubMembership.Status.REQUESTED,
                )
        except IntegrityError:
            existing = ClubMembership.objects.get(user=user, club=club)
    if existing.status == ClubMembership.Status.ACTIVE:
        raise ValidationError(ALREADY_A_MEMBER)
    if existing.status == ClubMembership.Status.REQUESTED:
        return existing
    existing.status = ClubMembership.Status.REQUESTED
    existing.role = None
    existing.save()
    return existing


def add_member(*, actor, club: Club, user, role: ClubRole | None = None) -> ClubMembership:
    """Officer with can_manage_members adds a student as an active member.

    Same race as ``request_to_join``: the existence check can lose to a
    concurrent insert for the same (user, club) pair (e.g. two officers
    adding the same student at once). The create() runs in its own
    savepoint so the loser is reported the normal way, not a 500.
    """
    _require_approved(club)
    if not user_has_club_permission(actor, club, "can_manage_members"):
        raise ValidationError(CANNOT_MANAGE_MEMBERS)
    assigned_role = role or _plain_member_role(club)
    existing = ClubMembership.objects.filter(user=user, club=club).first()
    if existing is None:
        try:
            with transaction.atomic():
                return ClubMembership.objects.create(
                    user=user,
                    club=club,
                    role=assigned_role,
                    status=ClubMembership.Status.ACTIVE,
                )
        except IntegrityError:
            existing = ClubMembership.objects.get(user=user, club=club)
    if existing.status == ClubMembership.Status.ACTIVE:
        raise ValidationError(ALREADY_A_MEMBER)
    existing.status = ClubMembership.Status.ACTIVE
    existing.role = assigned_role
    existing.save()
    return existing


def approve_join_request(*, actor, club: Club, user) -> ClubMembership:
    """Anyone with can_approve_members (or the president fallback) activates a request."""
    _require_approved(club)
    if not user_has_club_permission(actor, club, "can_approve_members"):
        raise ValidationError(CANNOT_APPROVE_MEMBERS)
    existing = ClubMembership.objects.filter(user=user, club=club).first()
    if existing is None or existing.status != ClubMembership.Status.REQUESTED:
        raise ValidationError(NO_PENDING_REQUEST)
    existing.status = ClubMembership.Status.ACTIVE
    existing.role = existing.role or _plain_member_role(club)
    existing.save()
    return existing


def decline_join_request(*, actor, club: Club, user) -> ClubMembership:
    """Anyone with can_approve_members (or the president fallback) declines a
    request, the same permission ``approve_join_request`` checks. Unlike
    ``remove_member``, this only ever touches a still-pending request."""
    if not user_has_club_permission(actor, club, "can_approve_members"):
        raise ValidationError(CANNOT_APPROVE_MEMBERS)
    existing = ClubMembership.objects.filter(user=user, club=club).first()
    if existing is None or existing.status != ClubMembership.Status.REQUESTED:
        raise ValidationError(NO_PENDING_REQUEST)
    existing.status = ClubMembership.Status.REMOVED
    existing.save()
    return existing


def leave_club(*, user, club: Club) -> ClubMembership:
    """Voluntary leave, or withdrawal of a still-pending join request.

    Presidents cannot leave here — that is succession (task 8).
    """
    membership = (
        ClubMembership.objects.filter(
            user=user,
            club=club,
            status__in=[ClubMembership.Status.REQUESTED, ClubMembership.Status.ACTIVE],
        )
        .select_related("role")
        .first()
    )
    if membership is None:
        raise ValidationError(NOT_A_MEMBER)
    if membership.role_id and membership.role.rank == 1:
        raise ValidationError(PRESIDENT_MUST_TRANSFER)
    membership.status = ClubMembership.Status.REMOVED
    membership.role = None
    membership.save()
    return membership


def remove_member(*, actor, club: Club, user) -> ClubMembership:
    """Officer with can_manage_members removes a member. Not the president."""
    if actor == user:
        return leave_club(user=user, club=club)
    if not user_has_club_permission(actor, club, "can_manage_members"):
        raise ValidationError(CANNOT_MANAGE_MEMBERS)
    membership = ClubMembership.objects.filter(user=user, club=club).select_related("role").first()
    if membership is None or membership.status == ClubMembership.Status.REMOVED:
        raise ValidationError(USER_NOT_IN_CLUB)
    if membership.role_id and membership.role.rank == 1:
        raise ValidationError(CANNOT_REMOVE_PRESIDENT)
    membership.status = ClubMembership.Status.REMOVED
    membership.role = None
    membership.save()
    return membership

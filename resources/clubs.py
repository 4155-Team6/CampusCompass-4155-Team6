"""Club registration, approval, roles, and permission helpers.

Group B (Phase 7 Task 11) gates the event creation form with:

    from resources.clubs import user_can_post_events

    if not user_can_post_events(request.user, club):
        # hide or refuse the form

Roles are a fixed set per club. Clubs do not invent titles.
"""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models.signals import pre_delete
from django.dispatch import receiver
from django.urls import reverse

from resources import event_emails
from resources.models import RECRUITING_NOTE_MAX, Club, ClubMembership, ClubRole
from resources.notifications import notify
from resources.rate_limit import assert_can_submit

# Rank 1 president, 2 vice president, 3 officer, 4 treasurer, 5 plain member.
DEFAULT_CLUB_ROLES = (
    {
        "title": "President",
        "rank": 1,
        "can_post_events": True,
        "can_post_announcements": True,
        "can_edit_club_info": True,
        "can_manage_members": True,
        "can_approve_members": True,
    },
    {
        "title": "Vice President",
        "rank": 2,
        "can_post_events": True,
        "can_post_announcements": True,
        "can_edit_club_info": True,
        "can_manage_members": True,
        "can_approve_members": True,
    },
    {
        "title": "Officer",
        "rank": 3,
        "can_post_events": True,
        "can_post_announcements": True,
        "can_edit_club_info": True,
        "can_manage_members": False,
        "can_approve_members": False,
    },
    {
        "title": "Treasurer",
        "rank": 4,
        "can_post_events": False,
        "can_post_announcements": False,
        "can_edit_club_info": True,
        "can_manage_members": False,
        "can_approve_members": False,
    },
    {
        "title": "Member",
        "rank": 5,
        "can_post_events": False,
        "can_post_announcements": False,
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
                "can_post_announcements": spec["can_post_announcements"],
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
    event_emails.notify_club_decision(club, approved=True)
    return club


def reject_club(club: Club, *, reason: str) -> Club:
    """Keep the club hidden and store why. A blank reason is refused."""
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError({"rejection_reason": "A reason is required when rejecting a club."})
    club.status = Club.Status.REJECTED
    club.rejection_reason = reason
    club.save()
    event_emails.notify_club_decision(club, approved=False)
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


def user_can_edit_club_info(user, club: Club) -> bool:
    """True when ``user``'s active role on ``club`` has ``can_edit_club_info``
    (President, Vice President, Officer and Treasurer by default; Phase 18
    task 2). The Manage tab gates club-info edits on this."""
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    return user_has_club_permission(user, club, "can_edit_club_info")


NOT_ACCEPTING_MEMBERS = "This club is not accepting members yet."
ALREADY_A_MEMBER = "That student is already a member of this club."
CANNOT_APPROVE_MEMBERS = "You cannot approve join requests for this club."
CANNOT_MANAGE_MEMBERS = "You cannot manage members for this club."
CANNOT_REMOVE_PRESIDENT = "The president cannot be removed this way. Transfer ownership first."
NOT_A_MEMBER = "You are not a member of this club, or have no pending request."
NO_PENDING_REQUEST = "That student does not have a pending join request."
USER_NOT_IN_CLUB = "That student is not in this club."
NOT_THE_PRESIDENT = "Only the president can transfer ownership."
NOT_THE_NOMINEE = "Only the nominated member can accept or pass on the presidency."
NOT_AN_ACTIVE_MEMBER = "That student is not an active member of this club."
CANNOT_TRANSFER_TO_SELF = "Pick a different member."
ONLY_SITE_ADMIN_CAN_FORCE_TRANSFER = "Only a site admin can force-transfer ownership."
CANNOT_EDIT_CLUB_INFO = "You cannot edit this club's info."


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


def user_is_club_president(user, club: Club) -> bool:
    """True when ``user`` holds an active rank-1 membership on ``club``.

    The same rule ``transfer_presidency`` applies (and Group B's
    ``club_pages._transfer_shell_allowed``); used for the Manage tab's danger
    zone and to refuse a transfer submit with a 403 (Phase 18 task 9).
    """
    membership = _active_membership(user, club)
    return bool(membership and membership.role_id and membership.role.rank == 1)


def update_club_info(
    *,
    actor,
    club: Club,
    description: str,
    category: str,
    contact_email: str,
    meeting_info: str,
    website: str | None = None,
    recruiting: bool | None = None,
    recruiting_note: str | None = None,
) -> Club:
    """Save the fields a club leader may edit (Phase 18 task 9, plus the website and the
    recruiting switch and note).

    Refused with ``CANNOT_EDIT_CLUB_INFO`` unless ``user_can_edit_club_info``.
    Text fields are stripped and ``Club.clean()`` checks the contact email and that the website is
    https. ``website``, ``recruiting`` and ``recruiting_note`` stay as they are when left as None.
    Name, status and roles are never touched, and no notification is sent.
    Editing is not a new submission, so it does not count toward the cap.
    """
    if not user_can_edit_club_info(actor, club):
        raise ValidationError(CANNOT_EDIT_CLUB_INFO)
    club.description = (description or "").strip()
    club.category = category
    club.contact_email = (contact_email or "").strip()
    club.meeting_info = (meeting_info or "").strip()
    fields = ["description", "category", "contact_email", "meeting_info"]
    if website is not None:
        club.website = website.strip()
        fields.append("website")
    if recruiting is not None:
        club.recruiting = bool(recruiting)
        fields.append("recruiting")
    if recruiting_note is not None:
        club.recruiting_note = " ".join(recruiting_note.split())[:RECRUITING_NOTE_MAX]
        fields.append("recruiting_note")
    club.clean()
    club.save(update_fields=fields)
    return club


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
    event_emails.notify_join_answer(club, user, approved=True)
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
    event_emails.notify_join_answer(club, user, approved=False)
    return existing


def leave_club(*, user, club: Club) -> ClubMembership:
    """Voluntary leave, or withdrawal of a still-pending join request.

    A president who leaves is removed (role cleared) and the next-ranked
    active member is nominated — Phase 6 task 8 succession. If the
    departing user is instead the *current nominee* (hasn't accepted or
    passed on the presidency yet), re-run the same nomination, excluding
    them, rather than leaving a stale nominated_president pointing at
    someone no longer eligible to act on it (BUG-14).

    Locks the club row for the duration (see transfer_presidency's
    docstring for why) so this can't race a concurrent presidency change
    on the same club.

    An ``ACTIVE`` departure also cancels the user's registrations for this
    club's members-only events and archives any active events they
    created (Phase 7 tasks 6-7, resources/events.py) — not a withdrawn
    ``REQUESTED`` request, which never carried members-only access to
    begin with.
    """
    with transaction.atomic():
        club = Club.objects.select_for_update().get(pk=club.pk)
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
        was_active = membership.status == ClubMembership.Status.ACTIVE
        left_role = membership.role  # read before the membership's role is cleared below
        if membership.role_id and membership.role.rank == 1:
            _begin_succession(club, excluding=user)
        elif club.awaiting_president_confirmation and club.nominated_president_id == user.id:
            _begin_succession(club, excluding=user)
        membership.status = ClubMembership.Status.REMOVED
        membership.role = None
        membership.save()
        if was_active:
            # Local import: resources/events.py imports user_can_post_events
            # from this module, so importing it back at module load time
            # would be circular. See events.py's module docstring.
            from resources.events import (
                archive_events_created_by,
                cancel_members_only_registrations_on_departure,
            )

            cancel_members_only_registrations_on_departure(user, club)
            archive_events_created_by(user, club)
            _notify_officer_left(club, user, left_role)
        return membership


def _notify_officer_left(club: Club, user, role: ClubRole | None) -> None:
    """Tell the president and the vice president, in plain words, that an officer left.

    An officer is a Vice President, Officer or Treasurer (ranks 2 to 4); a president leaving has
    its own succession flow and a plain member leaving tells nobody. Nobody is asked to replace the
    officer. The person who left is never told about themselves.
    """
    if role is None or role.rank not in (2, 3, 4):
        return
    leaders = (
        ClubMembership.objects.filter(
            club=club, status=ClubMembership.Status.ACTIVE, role__rank__in=(1, 2)
        )
        .exclude(user=user)
        .select_related("user")
    )
    name = user.get_full_name().strip() or user.get_username()
    link = reverse("club_detail", args=[club.pk]) + "#manage-members"
    for leader in leaders:
        notify(
            user=leader.user,
            type="club",
            message=f"{name} left {club.name} ({role.title}). Nobody has to replace them.",
            link_url=link,
        )


def remove_member(*, actor, club: Club, user) -> ClubMembership:
    """Officer with can_manage_members removes a member. Not the president.

    Notifies the removed member (plan type ``club_removed``,
    07-pwa-and-phase6-plan.md line 931) — only here, not in ``leave_club``:
    a member who leaves voluntarily doesn't need telling they left. Same
    members-only-registration-cancel and created-events-archive side
    effects as an ``ACTIVE`` ``leave_club`` (Phase 7 tasks 6-7) — a
    ``REQUESTED`` row being removed never carried members-only access.
    """
    if actor == user:
        return leave_club(user=user, club=club)
    if not user_has_club_permission(actor, club, "can_manage_members"):
        raise ValidationError(CANNOT_MANAGE_MEMBERS)
    with transaction.atomic():
        club = Club.objects.select_for_update().get(pk=club.pk)
        membership = (
            ClubMembership.objects.filter(user=user, club=club).select_related("role").first()
        )
        if membership is None or membership.status == ClubMembership.Status.REMOVED:
            raise ValidationError(USER_NOT_IN_CLUB)
        if membership.role_id and membership.role.rank == 1:
            raise ValidationError(CANNOT_REMOVE_PRESIDENT)
        was_active = membership.status == ClubMembership.Status.ACTIVE
        # Same stale-nominee fallback as leave_club (BUG-14): an officer
        # removing the current nominee shouldn't leave the chain stuck.
        if club.awaiting_president_confirmation and club.nominated_president_id == user.id:
            _begin_succession(club, excluding=user)
        membership.status = ClubMembership.Status.REMOVED
        membership.role = None
        membership.save()
        notify(
            user=user,
            type="club_removed",
            message=f"You were removed from {club.name}.",
        )
        if was_active:
            # Local import: resources/events.py imports user_can_post_events
            # from this module, so importing it back at module load time
            # would be circular. See events.py's module docstring.
            from resources.events import (
                archive_events_created_by,
                cancel_members_only_registrations_on_departure,
            )

            cancel_members_only_registrations_on_departure(user, club)
            archive_events_created_by(user, club)
        return membership


def _assign_rank(membership: ClubMembership, rank: int) -> ClubMembership:
    seed_default_roles(membership.club)
    membership.role = membership.club.roles.get(rank=rank)
    membership.status = ClubMembership.Status.ACTIVE
    membership.save()
    return membership


def _clear_succession(club: Club) -> None:
    club.awaiting_president_confirmation = False
    club.nominated_president = None
    club.save(update_fields=["awaiting_president_confirmation", "nominated_president"])


def _next_ranked_membership(club: Club, *, excluding) -> ClubMembership | None:
    return (
        ClubMembership.objects.filter(
            club=club,
            status=ClubMembership.Status.ACTIVE,
            role__isnull=False,
        )
        .exclude(user=excluding)
        .select_related("user", "role")
        .order_by("role__rank", "user__username")
        .first()
    )


def _notify_nomination(club: Club, user) -> None:
    notify(
        user=user,
        type="club",
        message=(f"You've been nominated as president of {club.name}. Confirm or pass it on."),
    )
    event_emails.notify_nomination(club, user)


def _begin_succession(club: Club, *, excluding) -> None:
    next_member = _next_ranked_membership(club, excluding=excluding)
    club.awaiting_president_confirmation = True
    club.nominated_president = next_member.user if next_member else None
    club.save(update_fields=["awaiting_president_confirmation", "nominated_president"])
    if next_member:
        _notify_nomination(club, next_member.user)


def _require_active_member(club: Club, user) -> ClubMembership:
    membership = _active_membership(user, club)
    if membership is None:
        raise ValidationError(NOT_AN_ACTIVE_MEMBER)
    return membership


def transfer_presidency(*, actor, club: Club, user) -> ClubMembership:
    """Voluntary hand-off: actor (rank 1) becomes a plain member; user becomes president.

    Locks the club row (``select_for_update``) for the duration of the
    check-then-write: without it, two concurrent presidency changes on the
    same club (two transfers, or a transfer racing an accept/pass/force)
    can both read the outgoing president as still rank-1 and both commit,
    leaving two simultaneously-active "presidents" with no error raised to
    either caller — the same check-then-write race already fixed once in
    request_to_join/add_member, reachable here too without this lock. The
    lock forces the loser to re-read fresh state (after the winner commits)
    and fail its own check instead of corrupting the invariant that a club
    has at most one president. Every other function that can change who's
    president (accept/pass/force-transfer, and leave_club/remove_member
    when the departing user holds the role) takes the same lock, so they're
    all mutually exclusive on one club regardless of which combination of
    them races.
    """
    with transaction.atomic():
        club = Club.objects.select_for_update().get(pk=club.pk)
        actor_membership = _active_membership(actor, club)
        if not (actor_membership and actor_membership.role_id and actor_membership.role.rank == 1):
            raise ValidationError(NOT_THE_PRESIDENT)
        if actor == user:
            raise ValidationError(CANNOT_TRANSFER_TO_SELF)
        incoming = _require_active_member(club, user)
        _assign_rank(actor_membership, 5)
        incoming = _assign_rank(incoming, 1)
        _clear_succession(club)
        return incoming


def accept_nomination(*, user, club: Club) -> ClubMembership:
    """Nominee confirms and becomes rank-1 president. Locked — see
    transfer_presidency's docstring."""
    with transaction.atomic():
        club = Club.objects.select_for_update().get(pk=club.pk)
        if not club.awaiting_president_confirmation or club.nominated_president_id != getattr(
            user, "id", None
        ):
            raise ValidationError(NOT_THE_NOMINEE)
        membership = _require_active_member(club, user)
        membership = _assign_rank(membership, 1)
        _clear_succession(club)
        return membership


def pass_nomination(*, user, club: Club, to_user) -> Club:
    """Nominee hands the nomination to another active member. Locked — see
    transfer_presidency's docstring.

    Requires the acting nominee to still be an active member (BUG-13): a
    user who left or was removed after being nominated keeps
    nominated_president_id pointing at them until something re-nominates
    (see leave_club/remove_member), so without this check they could still
    redirect the presidency to anyone despite no longer being in the club.
    """
    with transaction.atomic():
        club = Club.objects.select_for_update().get(pk=club.pk)
        if not club.awaiting_president_confirmation or club.nominated_president_id != getattr(
            user, "id", None
        ):
            raise ValidationError(NOT_THE_NOMINEE)
        _require_active_member(club, user)
        if user == to_user:
            raise ValidationError(CANNOT_TRANSFER_TO_SELF)
        _require_active_member(club, to_user)
        club.nominated_president = to_user
        club.save(update_fields=["nominated_president"])
        _notify_nomination(club, to_user)
        return club


def force_transfer_presidency(*, club: Club, user, actor) -> ClubMembership:
    """Site admin installs ``user`` as president of any club, even if
    empty. Locked — see transfer_presidency's docstring."""
    if actor is None or not getattr(actor, "is_staff", False):
        raise ValidationError(ONLY_SITE_ADMIN_CAN_FORCE_TRANSFER)
    with transaction.atomic():
        club = Club.objects.select_for_update().get(pk=club.pk)
        for sitting in ClubMembership.objects.filter(
            club=club, status=ClubMembership.Status.ACTIVE, role__rank=1
        ).select_related("role"):
            _assign_rank(sitting, 5)
        membership = ClubMembership.objects.filter(user=user, club=club).first()
        if membership is None:
            seed_default_roles(club)
            membership = ClubMembership.objects.create(
                user=user,
                club=club,
                role=club.roles.get(rank=1),
                status=ClubMembership.Status.ACTIVE,
            )
        else:
            membership = _assign_rank(membership, 1)
        _clear_succession(club)
        return membership


@receiver(pre_delete, sender=settings.AUTH_USER_MODEL)
def _resume_succession_before_nominee_deleted(sender, instance, **kwargs):
    """The third BUG-14 trigger: a nominee's account can be deleted outright
    (admin-only — there's no self-service account deletion in this app).
    ``Club.nominated_president`` is SET_NULL, so without this the pointer
    would just go to None with the club stuck "awaiting confirmation" and
    nobody re-nominated, same as if nothing at all had happened. Runs
    pre_delete (not post_delete) so ``instance`` — and therefore which
    user's the nominee — is still known; by the time the actual DELETE
    executes moments later, these clubs' nominated_president already points
    elsewhere (or None, if nobody was left), so SET_NULL's own UPDATE
    matches zero rows for them.
    """
    for club in Club.objects.filter(
        nominated_president=instance, awaiting_president_confirmation=True
    ):
        _begin_succession(club, excluding=instance)

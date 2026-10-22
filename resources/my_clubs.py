"""A student's own club memberships for the Profile page and the My clubs page (Phase 19i).

Read-only. ``membership_queryset`` loads each membership with its club, role and the club's active
member count in one query, ordered pending requests first, then by role (President first, plain
members last), then by club name, so neither page asks the database anything per club.
``decorate`` adds the one role line and the one status pill both pages show, so that rule lives
here and not in two templates.
"""

from django.db.models import Case, Count, F, IntegerField, Q, Value, When
from django.db.models.functions import Lower

from .models import Club, ClubMembership

# A role with any of these can manage something about the club: that is what "Officer" means here.
OFFICER_FLAGS = (
    "can_post_events",
    "can_post_announcements",
    "can_edit_club_info",
    "can_manage_members",
    "can_approve_members",
)

# How many clubs the Profile page lists before "View all (N)".
PROFILE_CLUBS_SHOWN = 4
# How many cards a page of My clubs holds (the same as Browse clubs).
MY_CLUBS_PER_PAGE = 12


def membership_queryset(user):
    """``user``'s memberships of approved clubs, in the display order, with ``club``, ``role`` and
    ``active_member_count`` loaded. Pending club registrations are not here (they are under "Clubs
    I registered")."""
    return (
        ClubMembership.objects.filter(user=user, club__status=Club.Status.APPROVED)
        .select_related("club", "role")
        .annotate(
            pending_first=Case(
                When(status=ClubMembership.Status.REQUESTED, then=Value(0)),
                default=Value(1),
                output_field=IntegerField(),
            ),
            active_member_count=Count(
                "club__memberships",
                filter=Q(club__memberships__status=ClubMembership.Status.ACTIVE),
            ),
        )
        .order_by("pending_first", F("role__rank").asc(nulls_last=True), Lower("club__name"), "pk")
    )


def is_officer(membership) -> bool:
    """An active member whose role can manage something (read from the role already loaded)."""
    role = membership.role
    return (
        membership.status == ClubMembership.Status.ACTIVE
        and role is not None
        and any(getattr(role, flag) for flag in OFFICER_FLAGS)
    )


def role_line(membership) -> str:
    """ "Request pending", the role title (or "Member" for an active member with no role), or the
    status ("Removed")."""
    if membership.status == ClubMembership.Status.REQUESTED:
        return "Request pending"
    if membership.status == ClubMembership.Status.ACTIVE:
        return membership.role.title if membership.role_id else "Member"
    return membership.get_status_display()


def status_pill(membership) -> dict:
    """``{"key", "label", "tone"}``: Pending for a request, Officer for a managing role, Member for
    any other active member, else the status word."""
    if membership.status == ClubMembership.Status.REQUESTED:
        return {"key": "pending", "label": "Pending", "tone": "food"}
    if is_officer(membership):
        return {"key": "officer", "label": "Officer", "tone": "accent"}
    if membership.status == ClubMembership.Status.ACTIVE:
        return {"key": "member", "label": "Member", "tone": ""}
    return {"key": "other", "label": membership.get_status_display(), "tone": ""}


def decorate(memberships):
    """Give each membership ``role_line`` and ``pill``, and its club ``active_member_count`` (what
    the shared club card shows). Returns the same list."""
    memberships = list(memberships)
    for membership in memberships:
        membership.role_line = role_line(membership)
        membership.pill = status_pill(membership)
        membership.club.active_member_count = membership.active_member_count
    return memberships

"""A student's own club memberships for the Profile page and the My clubs page (Phase 19i).

Read-only. ``membership_queryset`` loads each membership with its club, role and the club's active
member count in one query, ordered pending requests first, then by role (President first, plain
members last), then by club name, so neither page asks the database anything per club.
``decorate`` adds the one role line and the one status pill both pages show, so that rule lives
here and not in two templates.
"""

from functools import reduce
from operator import or_

from django.db.models import Case, Count, F, IntegerField, Q, Value, When
from django.db.models.functions import Lower
from django.utils import timezone

from .club_pages import club_cards
from .list_search import words_filter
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

# ?filter= on My clubs (Phase 20l): "I lead" (an active member whose role can manage something),
# "Member" (any other active member) and "Pending" (a join request). Anything else means all.
FILTERS = ("lead", "member", "pending")
_OFFICER = reduce(or_, (Q(**{f"role__{flag}": True}) for flag in OFFICER_FLAGS))
_ACTIVE = Q(status=ClubMembership.Status.ACTIVE)
_FILTER_Q = {
    "lead": _ACTIVE & _OFFICER,
    "member": _ACTIVE & ~_OFFICER,  # a member with no role at all counts too
    "pending": Q(status=ClubMembership.Status.REQUESTED),
}


def clean_filter(value) -> str:
    """``value`` if it is one of ``FILTERS``, else "" (all). Never raises on junk."""
    return value if value in FILTERS else ""


def apply_filter(memberships, name):
    """``memberships`` narrowed to ``name`` (a value from ``clean_filter``; "" leaves it alone)."""
    return memberships.filter(_FILTER_Q[name]) if name else memberships


def filter_counts(user, query="") -> dict:
    """``{"all", "lead", "member", "pending"}``: how many of ``user``'s memberships of approved
    clubs (whose name has every word of ``query``, when there is one) each chip would show, in one query. "all" is every row the page can list, so a removed
    membership counts there and under no other chip."""
    memberships = ClubMembership.objects.filter(user=user, club__status=Club.Status.APPROVED)
    return memberships.filter(words_filter(query, "club__name")).aggregate(
        all=Count("pk"),
        **{name: Count("pk", filter=q) for name, q in _FILTER_Q.items()},
    )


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


def my_club_cards(user, memberships, now=None):
    """The My clubs cards for ``memberships`` (already ``decorate`` d): the Clubs home card data
    (initials, tone, next public event; ``club_pages.club_cards``) with the ``membership`` beside
    each, so the card can show its role line and pill. Two more queries however many cards."""
    cards = club_cards(user, [membership.club for membership in memberships], now or timezone.now())
    for card, membership in zip(cards, memberships, strict=True):
        card["membership"] = membership
    return cards

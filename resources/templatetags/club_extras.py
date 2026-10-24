"""Template filters for Group B's club pages.

Group D's ``club_detail`` view renders Group B's ``club_detail.html`` but
doesn't annotate the club with its member count, so the page asks for it
here instead of Group B changing D's view. Same reasoning for
``can_post_events``: the Manage section's "Post an event" link (Phase 7
task 11) needs Group A's permission check, which D's view context doesn't
carry. And for ``officers``/``is_active_member``/``roster``
(feature/club-page-changes): D's ``active_members`` context is only
populated for a viewer who can approve or manage members, but the officer
list is public and the full roster is meant for any active member — two
visibility tiers D's view doesn't compute, so the template asks here
instead of widening D's own gate.
"""

from django import template
from django.db.models import F

from resources.announcements import user_can_post_announcements
from resources.clubs import user_can_post_events
from resources.models import ClubMembership

register = template.Library()

_MEMBER_ORDER = (F("role__rank").asc(nulls_last=True), "user__username")

# Ranks 1-4 (President, Vice President, Officer, Treasurer) hold a title;
# rank 5 (Member) doesn't. See resources/clubs.py's DEFAULT_CLUB_ROLES.
_OFFICER_RANK_CEILING = 5


@register.filter
def active_member_count(club):
    """Number of ``active`` memberships on ``club`` (one query)."""
    return club.memberships.filter(status=ClubMembership.Status.ACTIVE).count()


@register.filter
def can_post_events(user, club):
    """True when ``user`` may create/manage events for ``club``."""
    return user_can_post_events(user, club)


@register.filter
def can_post_announcements(user, club):
    """True when ``user`` may post announcements for ``club``."""
    return user_can_post_announcements(user, club)


@register.filter
def officers(club):
    """Active members holding an officer role (rank 1-4), ordered by rank
    then username. Shown to every viewer, member or not — a public
    officer list is a reasonable thing to show about a student
    organization (owner decision); the full roster below isn't.
    """
    return (
        club.memberships.filter(
            status=ClubMembership.Status.ACTIVE, role__rank__lt=_OFFICER_RANK_CEILING
        )
        .select_related("user", "role")
        .order_by(*_MEMBER_ORDER)
    )


@register.filter
def is_active_member(user, club):
    """True when ``user`` holds any active membership on ``club`` — the
    gate for the full roster (``roster`` below), looser than D's
    can_approve/can_manage gate on ``active_members``.
    """
    if not getattr(user, "is_authenticated", False):
        return False
    return ClubMembership.objects.filter(
        user=user, club=club, status=ClubMembership.Status.ACTIVE
    ).exists()


@register.filter
def roster(club):
    """Every active member, officers and plain members alike — the full
    list a fellow member may see (a public roster of students is a
    privacy choice even with fake data, so this only renders behind
    ``is_active_member`` in the template, never for a non-member).
    """
    return (
        club.memberships.filter(status=ClubMembership.Status.ACTIVE)
        .select_related("user", "role")
        .order_by(*_MEMBER_ORDER)
    )


@register.filter
def short_name(user):
    """ "Marcus C." for a user with a name, the username when they have none, and "A former
    member" when the account is gone (announcements keep a post whose author left)."""
    if user is None:
        return "A former member"
    first, last = (user.first_name or "").strip(), (user.last_name or "").strip()
    if first and last:
        return f"{first} {last[0]}."
    return first or user.get_username()


@register.filter
def dict_get(mapping, key):
    """``mapping[key]`` or None, for a template that looks up an id (``counts|dict_get:item.pk``)."""
    return (mapping or {}).get(key)


@register.filter
def safe_website(value):
    """A club website as a link target: the address itself when it is a plain https URL, else the
    empty string, so a row saved without validation (a shell, an import) can never put a
    ``javascript:`` or ``data:`` address in an ``href``."""
    from resources.models import club_website_problem

    value = (value or "").strip()
    return "" if club_website_problem(value) else value


@register.filter
def initials(user):
    """Up to two capital letters from a person's name (or the first two of the username)."""
    words = (user.get_full_name() or user.get_username()).replace("-", " ").split()
    return "".join(word[0] for word in words[:2]).upper() or "?"

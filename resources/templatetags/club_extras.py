"""Template filters for Group B's club pages.

Group D's ``club_detail`` view renders Group B's ``club_detail.html`` but
doesn't annotate the club with its member count, so the page asks for it
here instead of Group B changing D's view. Same reasoning for
``can_post_events``: the Manage section's "Post an event" link (Phase 7
task 11) needs Group A's permission check, which D's view context doesn't
carry.
"""

from django import template

from resources.clubs import user_can_post_events
from resources.models import ClubMembership

register = template.Library()


@register.filter
def active_member_count(club):
    """Number of ``active`` memberships on ``club`` (one query)."""
    return club.memberships.filter(status=ClubMembership.Status.ACTIVE).count()


@register.filter
def can_post_events(user, club):
    """True when ``user`` may create/manage events for ``club``."""
    return user_can_post_events(user, club)

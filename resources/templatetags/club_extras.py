"""Template filters and tags for Group B's club pages.

Group D's ``club_detail`` view renders Group B's ``club_detail.html`` but
doesn't annotate the club with its member count, or say whether the viewer
may post events, so the page asks for both here instead of Group B
changing D's view.
"""

from django import template

from resources.clubs import user_can_post_events
from resources.models import ClubMembership

register = template.Library()


@register.filter
def active_member_count(club):
    """Number of ``active`` memberships on ``club`` (one query)."""
    return club.memberships.filter(status=ClubMembership.Status.ACTIVE).count()


@register.simple_tag(takes_context=True)
def can_post_events(context, club):
    """``{% can_post_events club as can_post %}``: Group D's
    ``user_can_post_events`` for the signed-in viewer (False when anonymous
    or when there is no request in the context). One query per call."""
    request = context.get("request")
    user = getattr(request, "user", None)
    return user_can_post_events(user, club)

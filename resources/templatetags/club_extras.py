"""Template filters for Group B's club pages.

Group D's ``club_detail`` view renders Group B's ``club_detail.html`` but
doesn't annotate the club with its member count, so the page asks for it
here instead of Group B changing D's view.
"""

from django import template

from resources.models import ClubMembership

register = template.Library()


@register.filter
def active_member_count(club):
    """Number of ``active`` memberships on ``club`` (one query)."""
    return club.memberships.filter(status=ClubMembership.Status.ACTIVE).count()

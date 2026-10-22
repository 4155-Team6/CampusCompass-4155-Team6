"""Small avatar helpers for the event, friends and building pages (Phase 20a).

Initials and color come from what the account already has: its name, and the
``ProfileDetails.avatar_color`` every user has had since Phase 19h. Read-only.
"""

from django import template

register = template.Library()

DEFAULT_TONE = "accent"


@register.filter
def initials(user):
    """Up to two capital letters: first and last name when both are set, else the first two
    characters of the username (the same rule as the Profile page)."""
    first, last = (user.first_name or "").strip(), (user.last_name or "").strip()
    if first and last:
        return (first[0] + last[0]).upper()
    return (first or last or user.username)[:2].upper()


@register.filter
def avatar_tone(user):
    """The user's chosen avatar color name (accent, quiet, food or park). Callers that list many
    people should ``select_related("profile_details")`` to avoid one query per person."""
    details = getattr(user, "profile_details", None)
    return details.avatar_color if details else DEFAULT_TONE

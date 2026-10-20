"""Post and read club announcements (Phase 17).

Group B's club page lists ``visible_announcements_for``. Group A's Updates
hook is ``notify`` from here so posting always writes the bell rows.
"""

from django.core.exceptions import ValidationError
from django.urls import reverse

from resources.clubs import user_has_club_permission
from resources.models import Club, ClubAnnouncement, ClubMembership
from resources.notifications import notify

CANNOT_POST_ANNOUNCEMENTS = "You cannot post announcements for this club."
TITLE_REQUIRED = "Give the announcement a title."


def user_can_post_announcements(user, club: Club) -> bool:
    """True when ``user`` has an active role with ``can_post_announcements``."""
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    return user_has_club_permission(user, club, "can_post_announcements")


def _is_active_member(user, club: Club) -> bool:
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    return ClubMembership.objects.filter(
        user=user, club=club, status=ClubMembership.Status.ACTIVE
    ).exists()


def visible_announcements_for(club: Club, viewer):
    """Announcements on ``club`` this viewer may see, pinned first.

    Members-only rows are hidden from non-members and anonymous viewers.
    """
    rows = ClubAnnouncement.objects.filter(club=club)
    if _is_active_member(viewer, club):
        return rows
    return rows.filter(audience=ClubAnnouncement.Audience.PUBLIC)


def post_announcement(
    *,
    actor,
    club: Club,
    title: str,
    body: str = "",
    pinned: bool = False,
    audience=ClubAnnouncement.Audience.MEMBERS,
) -> ClubAnnouncement:
    """Create one announcement and notify every other active member."""
    if not user_can_post_announcements(actor, club):
        raise ValidationError(CANNOT_POST_ANNOUNCEMENTS)
    title = (title or "").strip()
    if not title:
        raise ValidationError(TITLE_REQUIRED)
    announcement = ClubAnnouncement.objects.create(
        club=club,
        author=actor,
        title=title,
        body=body or "",
        pinned=bool(pinned),
        audience=audience or ClubAnnouncement.Audience.MEMBERS,
    )
    _notify_members(announcement)
    return announcement


def _notify_members(announcement: ClubAnnouncement) -> None:
    link = reverse("club_detail", args=[announcement.club_id])
    message = f"{announcement.club.name}: {announcement.title}"
    members = ClubMembership.objects.filter(
        club=announcement.club, status=ClubMembership.Status.ACTIVE
    ).exclude(user_id=announcement.author_id)
    for membership in members:
        notify(user=membership.user, type="club", message=message, link_url=link)

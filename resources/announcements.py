"""Post, read, edit, pin, delete and report club announcements (Phase 17, reworked for the
Manage announcements and Announcements tab boards).

Announcements are for members: only an active member of the club reads them (``audience`` is no
longer offered; a row saved as ``public`` is treated like any other). Who may post, edit, pin or
delete is the role flag ``can_post_announcements``. At most ``MAX_PINNED`` are pinned at a time;
pinning a further one asks which to unpin. Editing marks the post "edited" and tells nobody;
posting notifies the other members. A member can report a post once, not their own; the report
goes to the admin queue as a ``Report`` with target type ``announcement``.

Group B's club page lists ``visible_announcements_for`` and the Manage announcements page lists
``announcement_page``. Group A's Updates hook is ``notify`` from here so posting always writes the
bell rows.
"""

from dataclasses import dataclass

from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.urls import reverse
from django.utils import timezone

from resources import event_emails
from resources.clubs import user_has_club_permission
from resources.models import Club, ClubAnnouncement, ClubMembership, Report
from resources.notifications import notify
from resources.rate_limit import SubmissionLimitExceeded

CANNOT_POST_ANNOUNCEMENTS = "You cannot post announcements for this club."
TITLE_REQUIRED = "Give the announcement a title."
PIN_LIMIT = "Three announcements are already pinned. Choose one to unpin first."
NOT_PINNED_HERE = "That announcement is not one of the pinned ones."
POST_PIN_LIMIT = (
    "Three announcements are already pinned. Post this one unpinned, then pin it and choose "
    "which to unpin."
)
CANNOT_REPORT_OWN = "You can't report your own announcement."
ALREADY_REPORTED = "You already reported this announcement."
ONLY_MEMBERS_REPORT = "Only members of the club can report its announcements."
REPORT_REASONS = {
    "spam": "Spam or a scam",
    "inappropriate": "Inappropriate or harassing",
    "wrong": "Wrong or misleading information",
    "other": "Something else",
}
REPORT_REASON_REQUIRED = "Choose why you are reporting this announcement."

MAX_PINNED = 3
PAGE_SIZE = 10
SEARCH_MAX = 100
FILTER_ALL, FILTER_PINNED, FILTER_REPORTED = "all", "pinned", "reported"
FILTERS = (FILTER_ALL, FILTER_PINNED, FILTER_REPORTED)
# A report counts as "reported" until an admin has resolved or dismissed it.
_LIVE_REPORT = (Report.Status.OPEN, Report.Status.IN_PROGRESS)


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


def can_read_announcements(viewer, club: Club) -> bool:
    """True for an active member of ``club``: announcements are not shown to anyone else."""
    return _is_active_member(viewer, club)


def visible_announcements_for(club: Club, viewer):
    """Announcements on ``club`` this viewer may see, pinned first.

    Only an active member sees any; everyone else (visitors, other students, someone whose join
    request is still pending) gets an empty queryset.
    """
    rows = ClubAnnouncement.objects.filter(club=club)
    if can_read_announcements(viewer, club):
        return rows
    return rows.none()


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
    with transaction.atomic():
        if pinned:
            _lock_club(club)
        if pinned and _pinned_count(club) >= MAX_PINNED:
            raise ValidationError(POST_PIN_LIMIT)
        announcement = ClubAnnouncement.objects.create(
            club=club,
            author=actor,
            title=title,
            body=(body or "").strip(),
            pinned=bool(pinned),
            audience=audience or ClubAnnouncement.Audience.MEMBERS,
        )
    _notify_members(announcement)
    if announcement.pinned:
        event_emails.notify_pinned(announcement)
    return announcement


def _lock_club(club: Club) -> None:
    """Take the club's row lock for the rest of the transaction. The pinned limit is a rule about the
    whole club, and locking the pinned posts is not enough: two officers pinning at once both read
    the same pinned posts, neither sees the other's new pin, and the club ends up with four."""
    Club.objects.select_for_update().get(pk=club.pk)


def _pinned_count(club: Club) -> int:
    return ClubAnnouncement.objects.filter(club=club, pinned=True).count()


def _require_can_manage(actor, announcement: ClubAnnouncement) -> None:
    if not user_can_post_announcements(actor, announcement.club):
        raise ValidationError(CANNOT_POST_ANNOUNCEMENTS)


def edit_announcement(*, actor, announcement: ClubAnnouncement, title: str, body: str):
    """Change a post's title and text. Marks it "edited" only if something changed; tells nobody."""
    _require_can_manage(actor, announcement)
    title = (title or "").strip()
    body = (body or "").strip()
    if not title:
        raise ValidationError(TITLE_REQUIRED)
    if title == announcement.title and body == announcement.body:
        return announcement
    announcement.title = title
    announcement.body = body
    announcement.edited_at = timezone.now()
    announcement.save(update_fields=["title", "body", "edited_at"])
    return announcement


def delete_announcement(*, actor, announcement: ClubAnnouncement) -> None:
    """Remove a post for everyone. Notifications already sent stay; reports about it stay too."""
    _require_can_manage(actor, announcement)
    announcement.delete()


def set_pinned(*, actor, announcement: ClubAnnouncement, pinned: bool, replace=None):
    """Pin or unpin a post. At most ``MAX_PINNED`` are pinned: pinning one more raises
    ``ValidationError(PIN_LIMIT)`` unless ``replace`` names one of the pinned posts, which is
    unpinned in the same step."""
    _require_can_manage(actor, announcement)
    was_pinned = ClubAnnouncement.objects.filter(pk=announcement.pk, pinned=True).exists()
    with transaction.atomic():
        _lock_club(announcement.club)  # so two officers cannot both take the last slot
        pinned_now = list(
            ClubAnnouncement.objects.select_for_update()
            .filter(club=announcement.club, pinned=True)
            .exclude(pk=announcement.pk)
        )
        if not pinned:
            ClubAnnouncement.objects.filter(pk=announcement.pk).update(pinned=False)
            announcement.pinned = False
            return announcement
        if len(pinned_now) >= MAX_PINNED:
            if replace is None:
                raise ValidationError(PIN_LIMIT)
            if replace.pk not in {item.pk for item in pinned_now}:
                raise ValidationError(NOT_PINNED_HERE)
            ClubAnnouncement.objects.filter(pk=replace.pk).update(pinned=False)
        ClubAnnouncement.objects.filter(pk=announcement.pk).update(pinned=True)
        announcement.pinned = True
    if not was_pinned:
        event_emails.notify_pinned(announcement)
    return announcement


def live_report_counts(announcement_ids) -> dict[int, int]:
    """``{announcement id: reports an admin has not closed}`` for the ids given, one query."""
    rows = (
        Report.objects.filter(
            target_type=Report.TargetType.ANNOUNCEMENT,
            target_id__in=list(announcement_ids),
            status__in=_LIVE_REPORT,
        )
        .order_by()
        .values_list("target_id")
        .annotate(total=Count("id"))
    )
    return dict(rows)


def reported_by(user, announcement_ids) -> set[int]:
    """The ids among ``announcement_ids`` that ``user`` has reported (any status)."""
    if not getattr(user, "is_authenticated", False):
        return set()
    return set(
        Report.objects.filter(
            user=user,
            target_type=Report.TargetType.ANNOUNCEMENT,
            target_id__in=list(announcement_ids),
        ).values_list("target_id", flat=True)
    )


def report_announcement(*, user, announcement: ClubAnnouncement, reason: str, note: str = ""):
    """A member flags a post for the admin queue. Once per post, never your own.

    The club is not told who reported. ``reason`` is a key of ``REPORT_REASONS``.
    """
    if not _is_active_member(user, announcement.club):
        raise ValidationError(ONLY_MEMBERS_REPORT)
    if announcement.author_id == user.pk:
        raise ValidationError(CANNOT_REPORT_OWN)
    if reason not in REPORT_REASONS:
        raise ValidationError(REPORT_REASON_REQUIRED)
    note = " ".join((note or "").split())[:500]
    description = f"{REPORT_REASONS[reason]}." + (f" {note}" if note else "")
    try:
        with transaction.atomic():
            # "Once per post" is checked and then written, and nothing in the database enforces it, so
            # the post's row is locked: a double tap or two tabs would otherwise both pass the check.
            ClubAnnouncement.objects.select_for_update().filter(pk=announcement.pk).first()
            if reported_by(user, [announcement.pk]):
                raise ValidationError(ALREADY_REPORTED)
            return Report.objects.create(
                user=user,
                target_type=Report.TargetType.ANNOUNCEMENT,
                target_id=announcement.pk,
                description=description,
            )
    except SubmissionLimitExceeded as error:
        raise ValidationError(str(error)) from error


@dataclass
class AnnouncementPage:
    """What the Manage announcements page shows for one search, filter and page number."""

    pinned: list  # pinned posts matching the search (All and Pinned filters)
    rows: list  # the current page of the rest (or of the reported ones)
    page: object  # the Paginator page of ``rows``, for Previous/Next
    counts: dict  # {"all", "pinned", "reported"} for the whole club, ignoring the search
    report_counts: dict  # {announcement id: open reports}
    filter: str
    query: str


def announcement_page(club: Club, *, query="", filter=FILTER_ALL, page=1) -> AnnouncementPage:
    """The club's announcements narrowed by a title/text search and the All/Pinned/Reported
    filter, with the pinned posts shown first and the rest paginated ``PAGE_SIZE`` at a time."""
    if filter not in FILTERS:
        filter = FILTER_ALL
    query = " ".join((query or "").split())[:SEARCH_MAX]
    everything = ClubAnnouncement.objects.filter(club=club).select_related("author")
    reported_ids = {
        target_id
        for target_id in Report.objects.filter(
            target_type=Report.TargetType.ANNOUNCEMENT,
            target_id__in=everything.values("pk"),
            status__in=_LIVE_REPORT,
        ).values_list("target_id", flat=True)
    }
    counts = {
        "all": everything.count(),
        "pinned": everything.filter(pinned=True).count(),
        "reported": len(reported_ids),
    }
    matching = everything
    if query:
        matching = matching.filter(Q(title__icontains=query) | Q(body__icontains=query))
    if filter == FILTER_REPORTED:
        matching = matching.filter(pk__in=reported_ids)
    pinned = list(matching.filter(pinned=True)) if filter != FILTER_REPORTED else []
    rest = matching.filter(pinned=False) if filter != FILTER_PINNED else matching.none()
    if filter == FILTER_REPORTED:
        rest = matching
    paginator = Paginator(rest.order_by("-created_at", "-id"), PAGE_SIZE)
    current = paginator.get_page(page)
    shown = [item.pk for item in pinned] + [item.pk for item in current.object_list]
    return AnnouncementPage(
        pinned=pinned,
        rows=list(current.object_list),
        page=current,
        counts=counts,
        report_counts=live_report_counts(shown),
        filter=filter,
        query=query,
    )


def _notify_members(announcement: ClubAnnouncement) -> None:
    link = reverse("club_detail", args=[announcement.club_id])
    message = f"{announcement.club.name}: {announcement.title}"
    members = ClubMembership.objects.filter(
        club=announcement.club, status=ClubMembership.Status.ACTIVE
    ).exclude(user_id=announcement.author_id)
    for membership in members:
        notify(user=membership.user, type="club", message=message, link_url=link)


TAB_PAGE_SIZE = 10


def tab_announcements(rows, *, query="", page=1):
    """The Announcements tab's list: ``rows`` (already the viewer's, pinned first) narrowed by a
    title/text search, ``TAB_PAGE_SIZE`` at a time. Returns ``(Paginator page, normalised query)``.
    """
    query = " ".join((query or "").split())[:SEARCH_MAX]
    if query:
        needle = query.lower()
        rows = [r for r in rows if needle in r.title.lower() or needle in r.body.lower()]
    return Paginator(rows, TAB_PAGE_SIZE).get_page(page), query

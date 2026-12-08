"""The emails about events and clubs (task 14, docs/redesign/Email-Preview.dc.html).

Sent: an event you joined is cancelled or changed, you are removed from one, you are moved off a
waitlist, a reminder an hour before (and, if opted in, the day before), a club request or presidency
nomination, and a pinned club announcement (opt-in only). Never sent: someone joining or leaving, and
the registration itself; those are in-app only (see ``email_kinds``).

Every email goes through ``send_app_email``, so each one honours the student's per-kind choice, the
unconfirmed-address rule, the daily cap and the Outbox. The ``notify_*`` functions queue the work for
after the surrounding transaction commits and run it after the response (``run_in_background``): a
cancelled event with hundreds of registrants must not slow the page, and a rolled-back change must
never send. They take ids and read the rows again, so what is mailed is what was saved.
"""

import logging
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from .emailing import absolute_url, run_in_background, send_app_email
from .models import (
    Club,
    ClubAnnouncement,
    ClubMembership,
    EmailLog,
    EmailPreference,
    Event,
    EventRegistration,
)

logger = logging.getLogger(__name__)

OPEN_STATUSES = (EventRegistration.Status.REGISTERED, EventRegistration.Status.WAITLISTED)
HOUR_REMINDER_LEAD = timedelta(hours=1)
DAY_REMINDER_LEAD = timedelta(hours=24)
ANNOUNCEMENT_EXCERPT = 240


def after_commit(function, *args):
    """Run ``function(*args)`` once the current transaction has committed (at once outside one), in
    the background."""
    transaction.on_commit(lambda: run_in_background(function, *args))


# --- wording -------------------------------------------------------------------------------------


def when_text(event) -> str:
    """ "Thu, Oct 22, 6:00 to 8:30 PM" in campus time (the end gets its own date if it is another day)."""
    start, end = timezone.localtime(event.start_time), timezone.localtime(event.end_time)
    first = f"{start:%a, %b} {start.day}, {start.hour % 12 or 12}:{start:%M}"
    last = f"{end.hour % 12 or 12}:{end:%M} {end:%p}"
    if start.date() != end.date():
        return f"{first} {start:%p} to {end:%a, %b} {end.day}, {last}"
    if start.strftime("%p") == end.strftime("%p"):
        return f"{first} to {last}"
    return f"{first} {start:%p} to {last}"


def where_text(event) -> str:
    """The place as the event page names it: the room or resource, the building, any extra detail."""
    parts = [
        event.resource.name if event.resource_id else "",
        event.building.name if event.building_id else "",
        event.location_detail.strip(),
    ]
    return ", ".join(part for part in parts if part) or "Place to be announced"


def snapshot(event) -> dict:
    """What a student reads about when and where, taken before an edit so ``notify_event_changed``
    can tell what moved."""
    event = Event.objects.select_related("building", "resource").get(pk=event.pk)
    return {"when": when_text(event), "where": where_text(event)}


def _event_url(event) -> str:
    return absolute_url(reverse("event_detail", args=[event.pk]))


def _deliver(user, kind, subject, heading, intro, *, details=(), note="", cta=None):
    """Send one ``notice.html`` email to ``user``'s address; ``cta`` is ``(label, url)``."""
    context = {"heading": heading, "intro": intro, "details": list(details), "note": note}
    if cta:
        context["cta_label"], context["cta_url"] = cta
    return send_app_email(kind, user.email, subject, "email/notice.html", context, user=user)


def _users(ids):
    return get_user_model().objects.filter(pk__in=ids, is_active=True).exclude(email="")


def _event(pk):
    """The event an email is about, or None when there is nothing to send: it was deleted, has
    ended, or is a demo session."""
    return (
        Event.objects.select_related("club", "building", "resource")
        .filter(pk=pk, is_demo=False, end_time__gt=timezone.now())
        .first()
    )


# --- events --------------------------------------------------------------------------------------


def _send_event_cancelled(event_id, user_ids):
    event = _event(event_id)
    if event is None:
        return
    for user in _users(user_ids):
        _deliver(
            user,
            "event_changed",
            f"Cancelled: {event.title}",
            "Event cancelled",
            f"{event.title} on {when_text(event)} was cancelled by the organizers.",
            note="Your registration was removed. No action needed.",
            cta=("Find another event", absolute_url(reverse("events"))),
        )


def notify_event_cancelled(event, user_ids):
    """Tell everyone with an open registration (``user_ids``) that ``event`` was cancelled."""
    if user_ids:
        after_commit(_send_event_cancelled, event.pk, list(user_ids))


def _send_event_changed(event_id, user_ids, before):
    event = _event(event_id)
    if event is None or event.status != Event.Status.ACTIVE:
        return
    after = {"when": when_text(event), "where": where_text(event)}
    details = []
    if before["when"] != after["when"]:
        details.append(f"New time: {after['when']} (was {before['when']})")
    if before["where"] != after["where"]:
        details.append(f"New place: {after['where']} (was {before['where']})")
    for user in _users(user_ids):
        _deliver(
            user,
            "event_changed",
            f"Changed: {event.title}",
            "Event changed",
            f"{event.title} has new details.",
            details=details,
            cta=("View event", _event_url(event)),
        )


def notify_event_changed(event, before):
    """After an edit, tell open registrants when or where ``event`` moved (``before`` is
    ``snapshot(event)`` taken ahead of the edit). Nothing is sent if neither changed, so fixing a
    typo in the description stays quiet."""
    if event.status != Event.Status.ACTIVE or event.end_time <= timezone.now():
        return
    after = snapshot(event)
    if after == before:
        return
    ids = list(
        EventRegistration.objects.filter(event=event, status__in=OPEN_STATUSES).values_list(
            "user_id", flat=True
        )
    )
    if ids:
        after_commit(_send_event_changed, event.pk, ids, before)


def _send_removed(event_id, user_id):
    event = _event(event_id)
    if event is None:
        return
    for user in _users([user_id]):
        _deliver(
            user,
            "event_changed",
            f"Removed from {event.title}",
            "You were removed from an event",
            f"An organizer removed you from {event.title} on {when_text(event)}.",
            note="You can't register for this event again.",
            cta=("Find another event", absolute_url(reverse("events"))),
        )


def notify_removed(event, user):
    """Tell ``user`` an organizer removed them from ``event``."""
    after_commit(_send_removed, event.pk, user.pk)


def _send_off_waitlist(event_id, user_id, by_organizer):
    event = _event(event_id)
    if event is None:
        return
    for user in _users([user_id]):
        _deliver(
            user,
            "waitlist_promotion",
            f"You're in: {event.title}",
            "You're off the waitlist",
            (
                f"An organizer added you to {event.title}."
                if by_organizer
                else f"A seat opened up for {event.title}."
            ),
            details=[when_text(event), where_text(event)],
            cta=("View event", _event_url(event)),
        )


def notify_off_waitlist(event, user, *, by_organizer=False):
    """Tell ``user`` they moved from the waitlist of ``event`` to a seat."""
    after_commit(_send_off_waitlist, event.pk, user.pk, by_organizer)


# --- reminders -----------------------------------------------------------------------------------


def _lead_text(start, now) -> str:
    minutes = max(1, round((start - now).total_seconds() / 60))
    if minutes >= 55:
        return "1 hour"
    return f"{minutes} minute{'s' if minutes != 1 else ''}"


def _send_reminder(registration, kind, now):
    """Send one reminder; returns the Outbox row (None when nothing was to be sent)."""
    event, user = registration.event, registration.user
    if not user.is_active or not user.email:
        return None
    if kind == "reminder_hour":
        lead = _lead_text(event.start_time, now)
        subject = f"Starting in {lead}: {event.title}"
        heading = f"Starting in {lead}"
        intro = f"{event.title} starts at {timezone.localtime(event.start_time):%-I:%M %p}."
    else:
        subject = f"Tomorrow: {event.title}"
        heading = "Tomorrow"
        intro = f"{event.title} is on {when_text(event)}."
    return _deliver(
        user,
        kind,
        subject,
        heading,
        intro,
        details=[where_text(event)],
        note="Turn off reminders in your email settings." if kind == "reminder_hour" else "",
        cta=("View event", _event_url(event)),
    )


def _give_back_claim(registration, field, claimed_at) -> None:
    """Undo ``send_reminder_emails``'s claim so the reminder is due again (only if it is still the
    claim this run made)."""
    EventRegistration.objects.filter(pk=registration.pk, **{field: claimed_at}).update(
        **{field: None}
    )


def send_reminder_emails(*, now=None) -> int:
    """Email the reminders that are due; returns how many registrations were handled.

    An hour reminder goes to everyone registered (not waitlisted) for an active event that starts
    within the next hour; a day reminder to those for events starting in more than an hour and at most
    24 hours. Each registration is claimed with one conditional UPDATE before its email is built, so a
    second run, or two running at once, sends nothing twice. A claimed reminder that the student turned
    off is still claimed: it is logged in the Outbox as skipped and is not retried later.
    """
    now = now or timezone.now()
    handled = 0
    for kind, field, window in (
        ("reminder_hour", "hour_reminder_emailed_at", (now, now + HOUR_REMINDER_LEAD)),
        (
            "reminder_day",
            "day_reminder_emailed_at",
            (now + HOUR_REMINDER_LEAD, now + DAY_REMINDER_LEAD),
        ),
    ):
        due = EventRegistration.objects.filter(
            status=EventRegistration.Status.REGISTERED,
            event__status=Event.Status.ACTIVE,
            event__is_demo=False,
            event__start_time__gt=window[0],
            event__start_time__lte=window[1],
            **{f"{field}__isnull": True},
        ).select_related("event", "event__building", "event__resource", "user")
        for registration in due:
            claimed = EventRegistration.objects.filter(
                pk=registration.pk, **{f"{field}__isnull": True}
            ).update(**{field: now})
            if not claimed:
                continue
            # One bad reminder must not stop the rest of the run. A reminder that could not be sent
            # (an exception, or the provider refusing it) gives its claim back so the next run
            # tries again while the window is open; one that was skipped on purpose (the student
            # turned it off, or has no address) stays claimed.
            try:
                row = _send_reminder(registration, kind, now)
            except Exception:
                logger.exception(
                    "The %s reminder for registration %s could not be sent; it will be retried.",
                    kind,
                    registration.pk,
                )
                _give_back_claim(registration, field, now)
                continue
            if row is not None and row.status == EmailLog.Status.FAILED:
                logger.warning(
                    "The %s reminder for registration %s failed (%s); it will be retried.",
                    kind,
                    registration.pk,
                    row.error,
                )
                _give_back_claim(registration, field, now)
                continue
            handled += 1
    return handled


# --- clubs ---------------------------------------------------------------------------------------


def _club_url(club) -> str:
    return absolute_url(reverse("club_detail", args=[club.pk]))


def _send_join_answer(club_id, user_id, approved):
    club = Club.objects.filter(pk=club_id).first()
    if club is None:
        return
    for user in _users([user_id]):
        if approved:
            _deliver(
                user,
                "club_requests",
                f"You're in: {club.name}",
                "Your request was approved",
                f"You're now a member of {club.name}.",
                cta=("View club", _club_url(club)),
            )
        else:
            _deliver(
                user,
                "club_requests",
                f"Your request to join {club.name}",
                "Your request was declined",
                f"The officers of {club.name} declined your request to join.",
                cta=("Find another club", absolute_url(reverse("club_list"))),
            )


def notify_join_answer(club, user, *, approved):
    """Tell ``user`` whether the officers of ``club`` approved their request to join."""
    after_commit(_send_join_answer, club.pk, user.pk, approved)


def _send_club_decision(club_id, approved):
    club = Club.objects.select_related("submitted_by").filter(pk=club_id).first()
    if club is None:
        return
    for user in _users([club.submitted_by_id]):
        if approved:
            _deliver(
                user,
                "club_requests",
                f"Approved: {club.name}",
                "Your club was approved",
                f"{club.name} is now listed, and you are its president.",
                cta=("View club", _club_url(club)),
            )
        else:
            _deliver(
                user,
                "club_requests",
                f"Not approved: {club.name}",
                "Your club was not approved",
                f"{club.name} was not approved.",
                note=f"Reason: {club.rejection_reason}" if club.rejection_reason else "",
            )


def notify_club_decision(club, *, approved):
    """Tell the student who submitted ``club`` whether an administrator approved it."""
    if club.submitted_by_id is not None:
        after_commit(_send_club_decision, club.pk, approved)


def _send_nomination(club_id, user_id):
    club = Club.objects.filter(pk=club_id).first()
    if club is None:
        return
    for user in _users([user_id]):
        _deliver(
            user,
            "club_requests",
            f"Nominated as president of {club.name}",
            "You were nominated as president",
            f"You've been nominated as president of {club.name}. Confirm or pass it on.",
            cta=("Respond", _club_url(club)),
        )


def _send_club_invite(invite_id):
    # Imported here: club_invites imports this module for its own notifier.
    from .club_invites import INVITE_DAYS
    from .models import ClubInvite

    invite = (
        ClubInvite.objects.select_related("club", "invited_by")
        .filter(pk=invite_id, status=ClubInvite.Status.PENDING)
        .first()
    )
    if invite is None:
        return  # answered or withdrawn before the email went out
    by = invite.invited_by.username if invite.invited_by_id else "A club officer"
    for user in _users([invite.invited_user_id]):
        _deliver(
            user,
            "club_invite",
            f"You're invited to join {invite.club.name}",
            "You're invited to join a club",
            f"{by} invited you to join {invite.club.name}.",
            note=f"The invite works for {INVITE_DAYS} days. Accept or decline it on the club page.",
            cta=("See the invite", _club_url(invite.club)),
        )


def notify_club_invite(invite):
    """Email the invited student, once the invite is committed."""
    after_commit(_send_club_invite, invite.pk)


def _send_leader_change(club_id, user_id, suspended_id, restored):
    """The email for a leader of ``club`` about ``suspended`` being suspended (or back). Says who and
    which club, nothing about why. Never raises: a notice must not break the suspension."""
    try:
        from .suspension_notices import display_name, restored_text, suspended_text

        club = Club.objects.filter(pk=club_id).first()
        suspended = get_user_model().objects.filter(pk=suspended_id).first()
        if club is None or suspended is None:
            return
        name = display_name(suspended)
        for user in _users([user_id]):
            _deliver(
                user,
                "club_leader_suspended",
                f"{club.name}: {name} is back" if restored else f"{club.name}: {name} is suspended",
                f"{name} is back" if restored else f"{name} is suspended",
                restored_text(name, club) if restored else suspended_text(name, club),
                cta=("Open the club", _club_url(club)),
            )
    except Exception:
        logger.exception("Could not email the club-leader notice for club %s.", club_id)


def notify_club_leader_change(club, user, suspended, *, restored):
    """Email ``user`` (a leader of ``club``) that ``suspended`` is suspended, or back."""
    after_commit(_send_leader_change, club.pk, user.pk, suspended.pk, restored)


def notify_nomination(club, user):
    """Tell ``user`` they were nominated to be president of ``club``."""
    after_commit(_send_nomination, club.pk, user.pk)


def _send_pinned(announcement_id):
    announcement = (
        ClubAnnouncement.objects.select_related("club").filter(pk=announcement_id).first()
    )
    if announcement is None or not announcement.pinned:
        return
    # Opt-in only: the kind is off by default, so only members with a saved "on" are looked up, and
    # one query replaces a preference check per member.
    opted_in = EmailPreference.objects.filter(
        kind="club_announcements",
        enabled=True,
        user__in=ClubMembership.objects.filter(
            club=announcement.club, status=ClubMembership.Status.ACTIVE
        ).values("user_id"),
    ).values_list("user_id", flat=True)
    body = " ".join(announcement.body.split())
    if len(body) > ANNOUNCEMENT_EXCERPT:
        body = body[: ANNOUNCEMENT_EXCERPT - 1].rstrip() + "…"
    for user in _users(opted_in).exclude(pk=announcement.author_id):
        _deliver(
            user,
            "club_announcements",
            f"Pinned in {announcement.club.name}: {announcement.title}",
            announcement.title,
            f"Pinned in {announcement.club.name}.",
            details=[body] if body else [],
            cta=("View announcement", _club_url(announcement.club)),
        )


def notify_pinned(announcement):
    """Email the members of the club who opted in to pinned announcements."""
    after_commit(_send_pinned, announcement.pk)

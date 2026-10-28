"""Phase 18 task 11 (Group E): the club role matrix as one table.

Every viewer standing (anonymous, signed in but not a member, a pending request, a removed
member, and each role in ``DEFAULT_CLUB_ROLES``) against every action a club offers is run
through the real URL and judged by what changed in the database, not by a helper's return value.
``EXPECTED`` is written out by hand. A new role or action, or a changed role flag, fails
``test_the_table_covers_every_role_and_action`` or a cell, instead of leaving a silent gap.
"""

import itertools
from datetime import UTC, datetime, timedelta
from unittest import mock

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from resources.clubs import DEFAULT_CLUB_ROLES, seed_default_roles
from resources.models import (
    Club,
    ClubAnnouncement,
    ClubInvite,
    ClubMembership,
    Event,
    EventRegistration,
)

pytestmark = pytest.mark.django_db
User = get_user_model()
_counter = itertools.count(1)

ROLES = [spec["title"] for spec in DEFAULT_CLUB_ROLES]
OUTSIDERS = ["anonymous", "non-member", "pending request", "removed member"]
VIEWERS = OUTSIDERS + ROLES
ACTIONS = [
    "view",
    "edit club",
    "manage members",
    "post announcement",
    "create event",
    "register for event",
    "register for members-only event",
]

# True = the action takes effect; False = refused and nothing changes. One row per action, one
# column per viewer in VIEWERS order: anonymous, non-member, pending, removed, then the five roles
# (President, Vice President, Officer, Treasurer, Member).
_T, _F = True, False
EXPECTED = {
    #                                 anon non  pend rem  Pres VP   Off  Tre  Mem
    "view": [_T, _T, _T, _T, _T, _T, _T, _T, _T],
    "edit club": [_F, _F, _F, _F, _T, _T, _T, _T, _F],
    "manage members": [_F, _F, _F, _F, _T, _T, _F, _F, _F],
    "post announcement": [_F, _F, _F, _F, _T, _T, _T, _F, _F],
    "create event": [_F, _F, _F, _F, _T, _T, _T, _F, _F],
    "register for event": [_F, _T, _T, _T, _T, _T, _T, _T, _T],
    "register for members-only event": [_F, _F, _F, _F, _T, _T, _T, _T, _T],
}


@pytest.fixture(autouse=True)
def plain_static_files(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def build_club():
    """An approved club, one person per standing, a public event and a members-only event."""
    club = Club.objects.create(name=f"Matrix {next(_counter)}", status=Club.Status.APPROVED)
    seed_default_roles(club)
    people = {}
    standings = [(title, club.roles.get(title=title), "active") for title in ROLES]
    standings += [("pending request", None, "requested"), ("removed member", None, "removed")]
    for label, role, status in standings:
        user = User.objects.create_user(username=f"{label.replace(' ', '-')}-{club.pk}")
        ClubMembership.objects.create(user=user, club=club, role=role, status=status)
        people[label] = user
    people["non-member"] = User.objects.create_user(username=f"non-member-{club.pk}")
    people["anonymous"] = None
    start = timezone.now() + timedelta(days=2)
    public = Event.objects.create(
        club=club, title="Public", start_time=start, end_time=start + timedelta(hours=1)
    )
    members_only = Event.objects.create(
        club=club,
        title="Members only",
        members_only=True,
        start_time=start,
        end_time=start + timedelta(hours=1),
    )
    target = User.objects.create_user(username=f"target-{club.pk}")
    return club, people, public, members_only, target


def attempt(client, action, club, public, members_only, target):
    """Perform ``action`` as the client's current user; return what changed (True = it took effect)."""
    if action == "view":
        return client.get(reverse("club_detail", args=[club.pk])).status_code == 200
    if action == "edit club":
        client.post(
            reverse("club_edit_info", args=[club.pk]),
            {"description": "Edited", "category": "other", "contact_email": "", "meeting_info": ""},
        )
        club.refresh_from_db()
        return club.description == "Edited"
    if action == "manage members":
        client.post(reverse("club_invite_member", args=[club.pk]), {"username": target.username})
        return ClubInvite.objects.filter(club=club, invited_user=target).exists()
    if action == "post announcement":
        client.post(
            reverse("club_announcements_manage", args=[club.pk]),
            {"title": "News", "body": "Hello"},
        )
        return ClubAnnouncement.objects.filter(club=club, title="News").exists()
    if action == "create event":
        # Noon local time, five days out. The form reads these as local time, and a time between
        # 1:00 and 2:00 on the night the clocks go back is ambiguous, so it is rejected; formatting
        # the UTC clock here landed in that hour on some days and made this case fail.
        day = timezone.localtime().replace(hour=12, minute=0) + timedelta(days=5)
        start = day.strftime("%Y-%m-%dT%H:%M")
        end = (day + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M")
        client.post(
            reverse("event_create", args=[club.pk]),
            {
                "title": "Made by matrix",
                "description": "",
                "event_type": Event.EventType.OTHER,
                "location_detail": "Somewhere",
                "start_time": start,
                "end_time": end,
                "waitlist_cap": 0,
            },
        )
        return Event.objects.filter(club=club, title="Made by matrix").exists()
    event = public if action == "register for event" else members_only
    client.post(reverse("event_register", args=[event.pk]))
    return EventRegistration.objects.filter(event=event).exists()


def test_the_table_covers_every_role_and_action():
    assert set(EXPECTED) == set(ACTIONS)
    assert all(len(row) == len(VIEWERS) for row in EXPECTED.values())
    assert ROLES == ["President", "Vice President", "Officer", "Treasurer", "Member"]


@pytest.mark.parametrize("action", ACTIONS)
@pytest.mark.parametrize("viewer", VIEWERS)
def test_role_matrix(client, viewer, action):
    club, people, public, members_only, target = build_club()
    if people[viewer] is not None:
        client.force_login(people[viewer])
    took_effect = attempt(client, action, club, public, members_only, target)
    assert took_effect == EXPECTED[action][VIEWERS.index(viewer)], f"{viewer} / {action}"


@pytest.mark.parametrize("hour", [0, 1, 2, 3, 6, 12, 23])
def test_create_event_does_not_depend_on_the_time_of_day(client, hour):
    """The clock-change night (1 November 2026) must not make the create-event case flaky."""
    club, people, public, members_only, target = build_club()
    client.force_login(people["President"])
    fake = datetime(2026, 10, 27, hour, 30, tzinfo=UTC)
    with mock.patch.object(timezone, "now", return_value=fake):
        assert attempt(client, "create event", club, public, members_only, target)

"""Phase 17 (Group D): club announcements, permission, rate limit, report queue.

Notify-on-post is included so the plan's acceptance criteria are met on this
branch (Group A's Updates hook). The club page list is enough for Group B
to restyle later.
"""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from resources.announcements import (
    CANNOT_POST_ANNOUNCEMENTS,
    post_announcement,
    user_can_post_announcements,
    visible_announcements_for,
)
from resources.clubs import add_member, approve_club, register_club
from resources.models import ClubAnnouncement, ClubMembership, Notification, Report
from resources.rate_limit import SUBMISSION_CAP, SubmissionLimitExceeded


def _approved_club():
    user_model = get_user_model()
    president = user_model.objects.create_user(username="pres")
    admin = user_model.objects.create_user(username="siteadmin")
    club = register_club(user=president, name="Chess Club")
    approve_club(club, approved_by=admin)
    return club, president


def _member(club, username="alex"):
    user = get_user_model().objects.create_user(username=username)
    add_member(actor=club.submitted_by, club=club, user=user)
    return user


@pytest.mark.django_db
def test_seeded_roles_give_officers_the_announcement_flag_but_not_members():
    club, president = _approved_club()
    member = _member(club)
    officer = get_user_model().objects.create_user(username="officer")
    ClubMembership.objects.create(
        user=officer,
        club=club,
        role=club.roles.get(rank=3),
        status=ClubMembership.Status.ACTIVE,
    )
    treasurer = get_user_model().objects.create_user(username="treasurer")
    ClubMembership.objects.create(
        user=treasurer,
        club=club,
        role=club.roles.get(rank=4),
        status=ClubMembership.Status.ACTIVE,
    )

    assert user_can_post_announcements(president, club) is True
    assert user_can_post_announcements(officer, club) is True
    assert user_can_post_announcements(treasurer, club) is False
    assert user_can_post_announcements(member, club) is False
    assert user_can_post_announcements(None, club) is False


@pytest.mark.django_db
def test_a_member_without_the_flag_cannot_post():
    club, president = _approved_club()
    member = _member(club)

    with pytest.raises(ValidationError, match=CANNOT_POST_ANNOUNCEMENTS):
        post_announcement(actor=member, club=club, title="Hi", body="Nope")
    assert ClubAnnouncement.objects.count() == 0


@pytest.mark.django_db
def test_announcements_are_for_members_only_even_a_row_saved_as_public():
    club, president = _approved_club()
    member = _member(club)
    stranger = get_user_model().objects.create_user(username="stranger")
    pending = get_user_model().objects.create_user(username="pending")
    ClubMembership.objects.create(user=pending, club=club, status=ClubMembership.Status.REQUESTED)
    post_announcement(actor=president, club=club, title="Members", body="Inside baseball")
    ClubAnnouncement.objects.create(
        club=club, author=president, title="Old public", audience=ClubAnnouncement.Audience.PUBLIC
    )

    assert {a.title for a in visible_announcements_for(club, member)} == {"Members", "Old public"}
    assert {a.title for a in visible_announcements_for(club, president)} == {
        "Members",
        "Old public",
    }
    for outsider in (stranger, pending, None):
        assert list(visible_announcements_for(club, outsider)) == []


@pytest.mark.django_db
def test_pinned_announcements_sort_above_newer_unpinned_ones():
    club, president = _approved_club()
    older_pinned = post_announcement(
        actor=president, club=club, title="Pinned", body="Keep me up", pinned=True
    )
    ClubAnnouncement.objects.filter(pk=older_pinned.pk).update(
        created_at=timezone.now() - timedelta(days=2)
    )
    older_pinned.refresh_from_db()
    newer = post_announcement(actor=president, club=club, title="Newer", body="Just posted")

    titles = [a.title for a in visible_announcements_for(club, president)]
    assert titles == ["Pinned", "Newer"]
    assert newer.created_at > older_pinned.created_at


@pytest.mark.django_db
def test_posting_notifies_each_member_except_the_author():
    club, president = _approved_club()
    alex = _member(club, "alex")
    blair = _member(club, "blair")

    post_announcement(actor=president, club=club, title="Practice", body="Thursday")

    messages = set(
        Notification.objects.filter(type="club").values_list("user__username", "message")
    )
    assert (alex.username, "Chess Club: Practice") in messages
    assert (blair.username, "Chess Club: Practice") in messages
    assert not Notification.objects.filter(user=president, type="club").exists()
    assert Notification.objects.filter(type="club").count() == 2


@pytest.mark.django_db
def test_an_announcement_counts_toward_the_shared_submission_cap():
    club, president = _approved_club()
    # register_club already used one of the president's 25 slots.
    for i in range(SUBMISSION_CAP - 1):
        Report.objects.create(
            user=president,
            target_type=Report.TargetType.BUILDING,
            target_id=1,
            description=f"r{i}",
        )

    with pytest.raises(SubmissionLimitExceeded):
        post_announcement(actor=president, club=club, title="Over", body="Cap")
    assert ClubAnnouncement.objects.count() == 0


@pytest.mark.django_db
def test_an_announcement_can_be_filed_in_the_report_queue():
    club, president = _approved_club()
    announcement = post_announcement(
        actor=president, club=club, title="Spam", body="Please report me"
    )

    report = Report.objects.create(
        user=_member(club, "reporter"),
        target_type=Report.TargetType.ANNOUNCEMENT,
        target_id=announcement.pk,
        description="This announcement is spam.",
    )

    assert report.status == Report.Status.OPEN
    assert Report.objects.filter(target_type=Report.TargetType.ANNOUNCEMENT).count() == 1


@pytest.mark.django_db
def test_club_page_lists_announcements_to_members_and_asks_others_to_join(client):
    club, president = _approved_club()
    member = _member(club)
    post_announcement(actor=president, club=club, title="Members only note", body="Secret")

    client.force_login(member)
    html = client.get(reverse("club_detail", args=[club.pk])).content.decode()
    assert "Members only note" in html
    assert 'name="title"' not in html  # a plain member gets no post form
    assert "Join the club to read announcements" not in html

    client.force_login(president)
    html = client.get(reverse("club_detail", args=[club.pk])).content.decode()
    assert "Members only note" in html
    assert reverse("club_announcements_manage", args=[club.pk]) in html  # the Manage link

    stranger = get_user_model().objects.create_user(username="stranger")
    for viewer in (stranger, None):
        if viewer is None:
            client.logout()
        else:
            client.force_login(viewer)
        html = client.get(reverse("club_detail", args=[club.pk])).content.decode()
        assert "Members only note" not in html
        assert "Join the club to read announcements" in html


@pytest.mark.django_db
def test_the_manage_page_post_creates_an_announcement_for_an_officer(client):
    club, president = _approved_club()
    client.force_login(president)
    response = client.post(
        reverse("club_announcements_manage", args=[club.pk]),
        {"title": "Meeting moved", "body": "Same room, new time."},
    )
    assert response.status_code == 302
    assert response["Location"] == reverse("club_announcements_manage", args=[club.pk])
    row = ClubAnnouncement.objects.get()
    assert row.title == "Meeting moved"
    assert row.author_id == president.pk
    assert row.audience == ClubAnnouncement.Audience.MEMBERS

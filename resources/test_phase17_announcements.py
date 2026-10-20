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
def test_members_only_announcement_is_hidden_from_non_members():
    club, president = _approved_club()
    member = _member(club)
    stranger = get_user_model().objects.create_user(username="stranger")
    members_only = post_announcement(
        actor=president,
        club=club,
        title="Members",
        body="Inside baseball",
        audience=ClubAnnouncement.Audience.MEMBERS,
    )
    public = post_announcement(
        actor=president,
        club=club,
        title="Public",
        body="Everyone",
        audience=ClubAnnouncement.Audience.PUBLIC,
    )

    member_titles = [a.title for a in visible_announcements_for(club, member)]
    stranger_titles = [a.title for a in visible_announcements_for(club, stranger)]
    anon_titles = [a.title for a in visible_announcements_for(club, None)]

    assert members_only in visible_announcements_for(club, member)
    assert members_only in visible_announcements_for(club, president)
    assert "Members" in member_titles
    assert "Public" in member_titles
    assert "Members" not in stranger_titles
    assert "Public" in stranger_titles
    assert "Members" not in anon_titles
    assert "Public" in anon_titles
    assert public in visible_announcements_for(club, stranger)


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
def test_club_page_lists_visible_announcements_and_hides_the_post_form_from_members(client):
    club, president = _approved_club()
    member = _member(club)
    post_announcement(
        actor=president,
        club=club,
        title="Members only note",
        body="Secret",
        audience=ClubAnnouncement.Audience.MEMBERS,
    )

    client.force_login(member)
    html = client.get(reverse("club_detail", args=[club.pk])).content.decode()
    assert "Members only note" in html
    assert 'name="title"' not in html

    client.force_login(president)
    html = client.get(reverse("club_detail", args=[club.pk])).content.decode()
    assert 'name="title"' in html

    stranger = get_user_model().objects.create_user(username="stranger")
    client.force_login(stranger)
    html = client.get(reverse("club_detail", args=[club.pk])).content.decode()
    assert "Members only note" not in html


@pytest.mark.django_db
def test_club_page_post_creates_an_announcement_for_an_officer(client):
    club, president = _approved_club()
    client.force_login(president)
    response = client.post(
        reverse("club_post_announcement", args=[club.pk]),
        {
            "title": "Meeting moved",
            "body": "Same room, new time.",
            "audience": ClubAnnouncement.Audience.PUBLIC,
        },
    )
    assert response.status_code == 302
    row = ClubAnnouncement.objects.get()
    assert row.title == "Meeting moved"
    assert row.author_id == president.pk
    assert row.audience == ClubAnnouncement.Audience.PUBLIC

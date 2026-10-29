"""Telling a club's other leaders when a leader is suspended and when they are back."""

import logging
from datetime import timedelta
from unittest import mock

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.urls import reverse
from django.utils import timezone

from resources import bans, emailing, suspension_notices
from resources.models import (
    Club,
    ClubMembership,
    EmailLog,
    EmailPreference,
    Event,
    Notification,
)
from resources.test_club_announcements import make_club

pytestmark = pytest.mark.django_db
User = get_user_model()

REASON = "Posted private phone numbers in tips"


@pytest.fixture(autouse=True)
def quiet_world(settings):
    cache.clear()
    settings.EMAIL_IN_BACKGROUND = False
    settings.SITE_URL = "https://compass.example"


@pytest.fixture
def commits(django_capture_on_commit_callbacks):
    return lambda: django_capture_on_commit_callbacks(execute=True)


def addressed(*users):
    for user in users:
        user.email = f"{user.username}@charlotte.edu"
        user.first_name = user.username.split("-")[0].title()
        user.last_name = "Smith"
        user.save()


def notices(user, kind="club_leader_suspended"):
    return list(Notification.objects.filter(user=user, type=kind))


def suspend(user, reason=REASON):
    admin = User.objects.get_or_create(username="the-admin", defaults={"is_staff": True})[0]
    return bans.ban_user(user, by=admin, reason=reason)


def make_vp(club):
    vp = User.objects.create_user(
        f"vp-{club.pk}", f"vp-{club.pk}@charlotte.edu", "pw-long-enough-1"
    )
    ClubMembership.objects.create(user=vp, club=club, role=club.roles.get(rank=2), status="active")
    return vp


# --- who is told -------------------------------------------------------------------------------
def test_a_suspended_president_is_reported_to_the_vp_officers_and_other_leaders():
    club, people = make_club()
    vp = make_vp(club)
    suspend(people["president"])
    for leader in (vp, people["officer"], people["treasurer"]):
        [note] = notices(leader)
        assert note.link_url == reverse("club_detail", args=[club.pk])
    assert club.name in notices(vp)[0].message


def test_the_message_is_word_for_word_what_was_asked():
    club, people = make_club()
    addressed(people["president"])
    suspend(people["president"])
    [note] = notices(people["officer"])
    assert note.message == (
        f"President Smith's account has been suspended, so they can't act for {club.name} "
        "right now. A club officer can ask an admin to update the role if needed."
    )


def test_plain_members_requesters_and_outsiders_are_not_told():
    club, people = make_club()
    suspend(people["president"])
    for name in ("member", "other", "requester", "outsider"):
        assert notices(people[name]) == [], name


def test_the_suspended_person_is_not_told_about_themselves():
    club, people = make_club()
    suspend(people["president"])
    assert notices(people["president"]) == []
    assert not Notification.objects.filter(
        user=people["president"], type="club_leader_suspended"
    ).exists()


def test_the_only_leader_tells_nobody():
    club = Club.objects.create(name="Solo", status=Club.Status.APPROVED)
    from resources.clubs import seed_default_roles

    seed_default_roles(club)
    solo = User.objects.create_user("solo-pres", "solo@charlotte.edu", "pw-long-enough-1")
    ClubMembership.objects.create(
        user=solo, club=club, role=club.roles.get(rank=1), status="active"
    )
    member = User.objects.create_user("just-a-member")
    ClubMembership.objects.create(
        user=member, club=club, role=club.roles.get(rank=5), status="active"
    )
    ban = suspend(solo)
    assert not Notification.objects.filter(type="club_leader_suspended").exists()
    bans.lift_ban(ban, by=None)
    assert not Notification.objects.filter(type="club_leader_restored").exists()


def test_an_officer_of_two_clubs_tells_each_clubs_leaders_with_that_clubs_name():
    first, people = make_club()
    second, others = make_club()
    ClubMembership.objects.create(
        user=people["officer"], club=second, role=second.roles.get(rank=3), status="active"
    )
    suspend(people["officer"])
    [a] = notices(people["president"])
    [b] = notices(others["president"])
    assert first.name in a.message and second.name not in a.message
    assert second.name in b.message and first.name not in b.message
    # leaders of a club the suspended person has no role in hear nothing
    third, third_people = make_club()
    assert notices(third_people["president"]) == []


def test_only_clubs_where_they_hold_a_leadership_role_count():
    club, people = make_club()
    suspend(people["member"])  # a plain member
    assert not Notification.objects.filter(type="club_leader_suspended").exists()


def test_removed_leaders_and_unapproved_clubs_do_not_count():
    club, people = make_club()
    ClubMembership.objects.filter(user=people["officer"], club=club).update(status="removed")
    suspend(people["president"])
    assert notices(people["officer"]) == []
    pending_club, pending_people = make_club(status=Club.Status.PENDING)
    suspend(pending_people["president"])
    assert notices(pending_people["officer"]) == []


def test_inactive_leaders_are_not_told():
    club, people = make_club()
    User.objects.filter(pk=people["officer"].pk).update(is_active=False)
    suspend(people["president"])
    assert notices(people["officer"]) == []
    assert len(notices(people["treasurer"])) == 1


# --- email -------------------------------------------------------------------------------------
def test_each_other_leader_is_emailed_with_the_new_kind(commits):
    club, people = make_club()
    addressed(*people.values())
    with commits():
        suspend(people["president"])
    rows = EmailLog.objects.filter(kind="club_leader_suspended", status="sent")
    assert sorted(rows.values_list("to", flat=True)) == sorted(
        [people["officer"].email, people["treasurer"].email]
    )


def test_the_email_kind_is_on_by_default_and_can_be_turned_off(commits):
    from resources.email_kinds import KINDS

    assert KINDS["club_leader_suspended"].default_on and KINDS["club_leader_suspended"].can_turn_off
    club, people = make_club()
    addressed(*people.values())
    EmailPreference.objects.create(
        user=people["officer"], kind="club_leader_suspended", enabled=False
    )
    with commits():
        suspend(people["president"])
    assert not EmailLog.objects.filter(
        kind="club_leader_suspended", to=people["officer"].email, status="sent"
    ).exists()
    assert EmailLog.objects.filter(
        kind="club_leader_suspended", to=people["officer"].email, status="skipped"
    ).exists()
    assert notices(people["officer"])  # the in-app notice is not an email: still there


# --- nothing leaks -----------------------------------------------------------------------------
def test_no_reason_date_or_admin_in_any_notice_or_email(commits):
    club, people = make_club()
    addressed(*people.values())
    with commits():
        ban = suspend(people["president"], reason="SECRET-REASON-xyz")
    with commits():
        bans.lift_ban(ban, by=User.objects.get(username="the-admin"))
    texts = [n.message for n in Notification.objects.filter(type__startswith="club_leader")]
    for row in EmailLog.objects.filter(kind="club_leader_suspended"):
        texts += [row.subject, row.body]
    assert texts
    banned_on = ban.banned_at.strftime("%b %-d, %Y")
    for text in texts:
        assert "SECRET-REASON" not in text and "the-admin" not in text
        assert banned_on not in text and ban.banned_at.strftime("%Y-%m-%d") not in text
        assert "reason" not in text.lower()


# --- the suspension itself must still work -----------------------------------------------------
def test_the_suspension_succeeds_if_the_notice_code_blows_up(caplog):
    club, people = make_club()
    with mock.patch.object(suspension_notices, "_tell", side_effect=RuntimeError("boom")):
        with caplog.at_level(logging.ERROR):
            ban = suspend(people["president"])
    assert bans.active_ban(people["president"]) == ban
    assert "boom" in caplog.text  # logged with its traceback, not swallowed silently


def test_the_suspension_succeeds_if_finding_the_leaders_fails(caplog):
    club, people = make_club()
    with mock.patch.object(
        suspension_notices, "leader_memberships", side_effect=RuntimeError("db")
    ):
        with caplog.at_level(logging.ERROR):
            ban = suspend(people["president"])
    assert bans.active_ban(people["president"]) == ban and "db" in caplog.text


def test_one_failing_recipient_does_not_stop_the_others(caplog):
    club, people = make_club()
    real = suspension_notices._tell

    def flaky(user, club, suspended, restored):
        if user.pk == people["officer"].pk:
            raise RuntimeError("one bad row")
        return real(user, club, suspended, restored)

    with mock.patch.object(suspension_notices, "_tell", flaky):
        suspend(people["president"])
    assert notices(people["officer"]) == [] and len(notices(people["treasurer"])) == 1


def test_a_failing_email_provider_does_not_stop_the_suspension_or_the_in_app_notice(commits):
    club, people = make_club()
    addressed(*people.values())
    provider = emailing.configured_provider()
    with mock.patch.dict(emailing._SENDERS, {provider: mock.Mock(side_effect=OSError("down"))}):
        with commits():
            ban = suspend(people["president"])
    assert bans.active_ban(people["president"]) == ban
    assert len(notices(people["officer"])) == 1
    assert EmailLog.objects.filter(kind="club_leader_suspended", status="failed").exists()


def test_the_email_step_raising_is_logged_and_contained(commits, caplog):
    club, people = make_club()
    addressed(*people.values())
    with mock.patch("resources.event_emails._deliver", side_effect=RuntimeError("template")):
        with caplog.at_level(logging.ERROR):
            with commits():
                ban = suspend(people["president"])
    assert bans.active_ban(people["president"]) == ban and "template" in caplog.text


# --- back ----------------------------------------------------------------------------------------
def test_lifting_tells_the_same_people_once(commits):
    club, people = make_club()
    addressed(*people.values())
    ban = suspend(people["president"])
    with commits():
        bans.lift_ban(ban, by=None)
        bans.lift_ban(ban, by=None)  # a second press, or a second administrator
    for leader in (people["officer"], people["treasurer"]):
        [note] = notices(leader, "club_leader_restored")
        assert note.message == (
            f"President Smith is back: their account is active again, so they can act for {club.name} again."
        )
    assert notices(people["member"], "club_leader_restored") == []
    assert notices(people["president"], "club_leader_restored") == []
    back = EmailLog.objects.filter(kind="club_leader_suspended", subject__contains="is back")
    assert back.count() == 2


def test_lifting_through_the_admin_action_tells_once(admin_client, commits):
    club, people = make_club()
    ban = suspend(people["president"])
    url = reverse("admin:resources_accountban_changelist")
    for _ in range(2):
        admin_client.post(url, {"action": "lift_selected", "_selected_action": [ban.pk]})
    assert len(notices(people["officer"], "club_leader_restored")) == 1


def test_suspending_again_after_lifting_tells_again():
    club, people = make_club()
    ban = suspend(people["president"])
    bans.lift_ban(ban, by=None)
    suspend(people["president"])
    assert len(notices(people["officer"])) == 2
    assert len(notices(people["officer"], "club_leader_restored")) == 1


def test_a_lifted_ban_no_longer_signs_the_cache_stale():
    club, people = make_club()
    ban = suspend(people["president"])
    assert bans.is_suspended(people["president"])
    bans.lift_ban(ban, by=None)
    assert not bans.is_suspended(people["president"])


# --- only notify ---------------------------------------------------------------------------------
def test_nothing_about_the_club_changes():
    club, people = make_club()
    start = timezone.now() + timedelta(days=2)
    Event.objects.create(
        club=club,
        title="Keep me",
        created_by=people["president"],
        start_time=start,
        end_time=start + timedelta(hours=1),
    )

    def state():
        return (
            list(
                ClubMembership.objects.order_by("pk").values_list(
                    "pk", "user_id", "role_id", "status"
                )
            ),
            list(Event.objects.order_by("pk").values_list("pk", "status", "title")),
            list(Club.objects.order_by("pk").values_list("pk", "status", "name", "description")),
        )

    before = state()
    ban = suspend(people["president"])
    assert state() == before
    bans.lift_ban(ban, by=None)
    assert state() == before


# --- the Manage tab note -------------------------------------------------------------------------
def manage_html(client, club, user):
    client.force_login(user)
    return client.get(reverse("club_detail", args=[club.pk])).content.decode()


def note_of(html):
    return [row for row in html.splitlines() if "is currently suspended" in row]


def test_officers_see_who_is_suspended_with_their_role_and_no_reason(client):
    club, people = make_club()
    addressed(*people.values())
    suspend(people["president"], reason="SECRET-REASON-xyz")
    html = manage_html(client, club, people["officer"])
    assert any(
        "President Smith (President) is currently suspended." in row for row in note_of(html)
    )
    assert "SECRET-REASON" not in html


def test_the_note_names_each_suspended_leader_and_their_own_role(client):
    club, people = make_club()
    vp = make_vp(club)
    addressed(*people.values(), vp)
    suspend(people["president"])
    suspend(vp)
    lines = " ".join(note_of(manage_html(client, club, people["officer"])))
    assert "(President) is currently suspended." in lines
    assert "(Vice President) is currently suspended." in lines


def test_plain_members_and_visitors_do_not_see_the_note(client):
    club, people = make_club()
    suspend(people["president"])
    assert note_of(manage_html(client, club, people["member"])) == []
    client.logout()
    assert note_of(client.get(reverse("club_detail", args=[club.pk])).content.decode()) == []


def test_the_note_is_gone_when_the_suspension_is_lifted(client):
    club, people = make_club()
    ban = suspend(people["president"])
    assert note_of(manage_html(client, club, people["officer"]))
    bans.lift_ban(ban, by=None)
    assert note_of(manage_html(client, club, people["officer"])) == []


def test_a_suspended_leader_of_another_club_does_not_show_here(client):
    club, people = make_club()
    other, other_people = make_club()
    suspend(other_people["president"])
    assert note_of(manage_html(client, club, people["officer"])) == []


def test_the_note_costs_no_extra_query_when_nobody_is_suspended(client, django_assert_num_queries):
    club, people = make_club()
    client.force_login(people["officer"])
    url = reverse("club_detail", args=[club.pk])
    client.get(url)
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    with CaptureQueriesContext(connection) as quiet:
        client.get(url)
    suspend(people["treasurer"])
    client.get(url)
    with CaptureQueriesContext(connection) as noisy:
        client.get(url)
    assert len(noisy) == len(quiet) + 1


def test_a_suspended_plain_member_is_not_in_the_note(client):
    club, people = make_club()
    suspend(people["member"])
    assert note_of(manage_html(client, club, people["officer"])) == []


def test_the_page_context_has_no_suspended_leaders_for_someone_who_cannot_manage(client):
    club, people = make_club()
    suspend(people["president"])
    client.force_login(people["member"])
    response = client.get(reverse("club_detail", args=[club.pk]))
    assert response.context["suspended_leaders"] == []
    client.force_login(people["officer"])
    response = client.get(reverse("club_detail", args=[club.pk]))
    assert [role for _, role in response.context["suspended_leaders"]] == ["President"]


def test_both_notice_types_show_under_clubs_on_the_updates_page():
    from resources.notifications import category_of

    assert category_of("club_leader_suspended") == "clubs"
    assert category_of("club_leader_restored") == "clubs"

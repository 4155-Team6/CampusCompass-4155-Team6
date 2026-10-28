"""Club invites: an officer invites a student, who accepts or declines (``club_invites``)."""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from resources import club_invites
from resources.club_invites import (
    ALREADY_INVITED,
    INVITE_EXPIRED,
    INVITE_LIMIT,
    INVITE_NOT_VALID_ANY_MORE,
    INVITES_PER_HOUR,
    SUSPENDED_CANNOT_JOIN,
    UNCONFIRMED_CANNOT_JOIN,
)
from resources.clubs import ALREADY_A_MEMBER, CANNOT_MANAGE_MEMBERS
from resources.models import (
    AccountBan,
    Club,
    ClubInvite,
    ClubMembership,
    EmailLog,
    EmailPreference,
    Notification,
    ProfileDetails,
)
from resources.test_club_announcements import make_club

pytestmark = pytest.mark.django_db
User = get_user_model()


@pytest.fixture(autouse=True)
def quiet_world(settings):
    cache.clear()  # the hourly invite counter lives in the cache
    settings.EMAIL_IN_BACKGROUND = False
    settings.SITE_URL = "https://compass.example"
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def commits(django_capture_on_commit_callbacks):
    return lambda: django_capture_on_commit_callbacks(execute=True)


def addressed(user):
    user.email = f"{user.username}@charlotte.edu"
    user.save()
    return user


def invite(club, actor, user):
    return club_invites.invite_member(actor=actor, club=club, user=user)


def accept(user, invite_row):
    return club_invites.accept_invite(user=user, invite_id=invite_row.pk)


def messages_of(error):
    return error.value.messages


# --- inviting ----------------------------------------------------------------------------------


def test_inviting_makes_a_pending_invite_and_no_membership():
    club, people = make_club()
    result = invite(club, people["president"], people["outsider"])
    assert result.outcome == "invited"
    row = ClubInvite.objects.get(club=club, invited_user=people["outsider"])
    assert row.status == "pending" and row.invited_by == people["president"]
    assert row.responded_at is None
    assert not ClubMembership.objects.filter(club=club, user=people["outsider"]).exists()


def test_the_invited_student_gets_a_notification_that_opens_the_club():
    club, people = make_club()
    invite(club, people["president"], people["outsider"])
    note = Notification.objects.get(user=people["outsider"], type="club_invite")
    assert people["president"].username in note.message and club.name in note.message
    assert note.link_url == reverse("club_detail", args=[club.pk])


def test_the_invited_student_gets_an_email_of_kind_club_invite(commits):
    club, people = make_club()
    target = addressed(people["outsider"])
    with commits():
        invite(club, people["president"], target)
    [row] = EmailLog.objects.filter(kind="club_invite", status=EmailLog.Status.SENT)
    assert row.to == target.email and club.name in row.subject
    assert "invited you to join" in row.subject or "invited to join" in row.subject


def test_the_email_respects_the_per_kind_setting(commits):
    club, people = make_club()
    target = addressed(people["outsider"])
    EmailPreference.objects.create(user=target, kind="club_invite", enabled=False)
    with commits():
        invite(club, people["president"], target)
    assert not EmailLog.objects.filter(kind="club_invite", status=EmailLog.Status.SENT).exists()
    assert EmailLog.objects.filter(kind="club_invite", status=EmailLog.Status.SKIPPED).exists()
    assert Notification.objects.filter(user=target, type="club_invite").exists()  # still in-app


def test_the_email_is_on_by_default():
    from resources.email_kinds import KINDS

    assert KINDS["club_invite"].default_on and KINDS["club_invite"].can_turn_off


def test_an_officer_without_member_rights_cannot_invite():
    club, people = make_club()
    with pytest.raises(ValidationError) as error:
        invite(club, people["officer"], people["outsider"])
    assert CANNOT_MANAGE_MEMBERS in error.value.messages
    assert not ClubInvite.objects.exists()


def test_you_cannot_invite_yourself():
    club, people = make_club()
    with pytest.raises(ValidationError) as error:
        invite(club, people["president"], people["president"])
    assert club_invites.CANNOT_INVITE_SELF in error.value.messages


def test_an_existing_member_cannot_be_invited():
    club, people = make_club()
    with pytest.raises(ValidationError) as error:
        invite(club, people["president"], people["member"])
    assert ALREADY_A_MEMBER in error.value.messages
    assert not ClubInvite.objects.exists()


def test_a_second_pending_invite_is_refused():
    club, people = make_club()
    invite(club, people["president"], people["outsider"])
    with pytest.raises(ValidationError) as error:
        invite(club, people["president"], people["outsider"])
    assert ALREADY_INVITED in error.value.messages
    assert ClubInvite.objects.count() == 1


def test_an_expired_invite_can_be_replaced():
    club, people = make_club()
    old = invite(club, people["president"], people["outsider"]).invite
    ClubInvite.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=15))
    new = invite(club, people["president"], people["outsider"]).invite
    old.refresh_from_db()
    assert old.status == "cancelled" and new.status == "pending" and new.pk != old.pk


def test_a_pending_join_request_is_approved_instead_and_the_officer_is_told(client):
    club, people = make_club()
    client.force_login(people["president"])
    response = client.post(
        reverse("club_invite_member", args=[club.pk]),
        {"username": people["requester"].username},
        follow=True,
    )
    membership = ClubMembership.objects.get(club=club, user=people["requester"])
    assert membership.status == ClubMembership.Status.ACTIVE
    assert not ClubInvite.objects.exists()
    assert "had already asked to join, so their request was approved" in response.content.decode()


def test_a_pending_invite_is_closed_when_their_request_is_approved_instead():
    club, people = make_club()
    stray = ClubInvite.objects.create(
        club=club, invited_user=people["requester"], invited_by=people["president"]
    )
    assert invite(club, people["president"], people["requester"]).outcome == "approved_request"
    stray.refresh_from_db()
    assert stray.status == "cancelled"


def test_an_unapproved_club_cannot_invite():
    club, people = make_club(status=Club.Status.PENDING)
    with pytest.raises(ValidationError):
        invite(club, people["president"], people["outsider"])


def test_the_officer_is_limited_per_hour_and_others_are_not():
    club, people = make_club()
    for number in range(INVITES_PER_HOUR):
        invite(club, people["president"], User.objects.create_user(f"guest{number}"))
    with pytest.raises(ValidationError) as error:
        invite(club, people["president"], User.objects.create_user("one-too-many"))
    assert INVITE_LIMIT in error.value.messages
    other = User.objects.create_user("vp-person")
    ClubMembership.objects.create(
        user=other, club=club, role=club.roles.get(rank=2), status=ClubMembership.Status.ACTIVE
    )
    assert invite(club, other, User.objects.create_user("another")).outcome == "invited"


def test_a_refused_invite_does_not_use_up_the_limit():
    club, people = make_club()
    for _ in range(INVITES_PER_HOUR + 5):
        with pytest.raises(ValidationError):
            invite(club, people["president"], people["member"])
    assert invite(club, people["president"], people["outsider"]).outcome == "invited"


# --- answering ---------------------------------------------------------------------------------


def make_invite(club, people, who="outsider"):
    return invite(club, people["president"], people[who]).invite


def test_accepting_makes_the_membership_with_the_plain_member_role():
    club, people = make_club()
    row = make_invite(club, people)
    membership = accept(people["outsider"], row)
    assert membership.status == ClubMembership.Status.ACTIVE and membership.role.rank == 5
    row.refresh_from_db()
    assert row.status == "accepted" and row.responded_at is not None


def test_accepting_tells_the_officer_who_invited():
    club, people = make_club()
    row = make_invite(club, people)
    accept(people["outsider"], row)
    note = Notification.objects.get(user=people["president"], type="club_invite_answer")
    assert people["outsider"].username in note.message and "accepted" in note.message


def test_declining_closes_it_without_a_membership_and_tells_the_officer():
    club, people = make_club()
    row = make_invite(club, people)
    club_invites.decline_invite(user=people["outsider"], invite_id=row.pk)
    row.refresh_from_db()
    assert row.status == "declined" and row.responded_at is not None
    assert not ClubMembership.objects.filter(club=club, user=people["outsider"]).exists()
    note = Notification.objects.get(user=people["president"], type="club_invite_answer")
    assert "declined" in note.message
    assert invite(club, people["president"], people["outsider"]).outcome == "invited"


def test_an_expired_invite_cannot_be_accepted():
    club, people = make_club()
    row = make_invite(club, people)
    ClubInvite.objects.filter(pk=row.pk).update(
        created_at=timezone.now() - timedelta(days=14, minutes=1)
    )
    with pytest.raises(ValidationError) as error:
        accept(people["outsider"], row)
    assert INVITE_EXPIRED in error.value.messages
    assert not ClubMembership.objects.filter(club=club, user=people["outsider"]).exists()


def test_a_13_day_old_invite_still_works():
    club, people = make_club()
    row = make_invite(club, people)
    ClubInvite.objects.filter(pk=row.pk).update(created_at=timezone.now() - timedelta(days=13))
    assert accept(people["outsider"], row).status == ClubMembership.Status.ACTIVE


def test_a_suspended_account_cannot_accept():
    club, people = make_club()
    row = make_invite(club, people)
    AccountBan.objects.create(user=people["outsider"], banned_by=people["president"])
    with pytest.raises(ValidationError) as error:
        accept(people["outsider"], row)
    assert SUSPENDED_CANNOT_JOIN in error.value.messages
    assert not ClubMembership.objects.filter(club=club, user=people["outsider"]).exists()


def test_an_unconfirmed_email_cannot_accept_while_confirmation_is_required(settings):
    settings.EMAIL_VERIFICATION_REQUIRED = True
    club, people = make_club()
    row = make_invite(club, people)
    ProfileDetails.objects.filter(user=people["outsider"]).update(email_verified=False)
    with pytest.raises(ValidationError) as error:
        accept(people["outsider"], row)
    assert UNCONFIRMED_CANNOT_JOIN in error.value.messages
    row.refresh_from_db()
    assert row.status == "pending"  # still there to accept after confirming


def test_an_unconfirmed_email_can_accept_when_confirmation_is_off(settings):
    settings.EMAIL_VERIFICATION_REQUIRED = False
    club, people = make_club()
    row = make_invite(club, people)
    ProfileDetails.objects.filter(user=people["outsider"]).update(email_verified=False)
    assert accept(people["outsider"], row).status == ClubMembership.Status.ACTIVE


def test_a_club_that_is_no_longer_open_refuses_with_its_message():
    club, people = make_club()
    row = make_invite(club, people)
    Club.objects.filter(pk=club.pk).update(status=Club.Status.REJECTED)
    with pytest.raises(ValidationError) as error:
        accept(people["outsider"], row)
    assert error.value.messages
    row.refresh_from_db()
    assert row.status == "pending"
    assert not ClubMembership.objects.filter(club=club, user=people["outsider"]).exists()


def test_if_the_officer_lost_the_right_to_add_members_the_invite_is_closed():
    club, people = make_club()
    row = make_invite(club, people)
    ClubMembership.objects.filter(club=club, user=people["president"]).update(
        role=club.roles.get(rank=5)
    )
    with pytest.raises(ValidationError) as error:
        accept(people["outsider"], row)
    assert INVITE_NOT_VALID_ANY_MORE in error.value.messages
    row.refresh_from_db()
    assert row.status == "cancelled"  # the closing survived the error


def test_someone_who_joined_in_the_meantime_just_has_the_invite_closed():
    club, people = make_club()
    row = make_invite(club, people)
    ClubMembership.objects.create(
        user=people["outsider"], club=club, role=club.roles.get(rank=5), status="active"
    )
    assert accept(people["outsider"], row).status == "active"
    row.refresh_from_db()
    assert row.status == "cancelled"
    assert ClubMembership.objects.filter(club=club, user=people["outsider"]).count() == 1


def test_only_the_invited_student_can_answer():
    club, people = make_club()
    row = make_invite(club, people)
    for action in (club_invites.accept_invite, club_invites.decline_invite):
        with pytest.raises(ValidationError) as error:
            action(user=people["member"], invite_id=row.pk)
        assert club_invites.NOT_YOUR_INVITE in error.value.messages
    row.refresh_from_db()
    assert row.status == "pending"


def test_an_answered_invite_cannot_be_answered_again():
    club, people = make_club()
    row = make_invite(club, people)
    accept(people["outsider"], row)
    with pytest.raises(ValidationError) as error:
        accept(people["outsider"], row)
    assert club_invites.INVITE_NOT_FOUND in error.value.messages


# --- cancelling and the Manage list ------------------------------------------------------------


def test_cancelling_closes_it_and_it_can_no_longer_be_accepted():
    club, people = make_club()
    row = make_invite(club, people)
    club_invites.cancel_invite(actor=people["president"], club=club, invite_id=row.pk)
    row.refresh_from_db()
    assert row.status == "cancelled"
    with pytest.raises(ValidationError):
        accept(people["outsider"], row)


def test_only_someone_who_can_manage_members_can_cancel():
    club, people = make_club()
    row = make_invite(club, people)
    with pytest.raises(ValidationError) as error:
        club_invites.cancel_invite(actor=people["officer"], club=club, invite_id=row.pk)
    assert CANNOT_MANAGE_MEMBERS in error.value.messages
    other_club, _ = make_club()
    with pytest.raises(ValidationError):
        club_invites.cancel_invite(actor=people["president"], club=other_club, invite_id=row.pk)


def manage_html(client, club, user, query=""):
    client.force_login(user)
    return client.get(reverse("club_detail", args=[club.pk]) + query).content.decode()


def test_the_manage_tab_lists_pending_invites_with_cancel_and_a_scroll_box(client):
    club, people = make_club()
    row = make_invite(club, people)
    html = manage_html(client, club, people["president"])
    section = html.split('id="manage-invites"')[1].split("</details>")[0]
    assert people["outsider"].username in section
    assert reverse("club_invite_cancel", args=[club.pk, row.pk]) in section
    assert "cc-manage-scroll" in section and "1 waiting" in section


def test_expired_and_answered_invites_are_not_listed(client):
    club, people = make_club()
    expired = make_invite(club, people)
    ClubInvite.objects.filter(pk=expired.pk).update(created_at=timezone.now() - timedelta(days=15))
    declined_user = User.objects.create_user("decliner")
    declined = invite(club, people["president"], declined_user).invite
    club_invites.decline_invite(user=declined_user, invite_id=declined.pk)
    section = (
        manage_html(client, club, people["president"])
        .split('id="manage-invites"')[1]
        .split("</details>")[0]
    )
    assert people["outsider"].username not in section and "decliner" not in section
    assert "No pending invites" in section and "0 waiting" in section


def test_the_invite_list_can_be_searched(client):
    club, people = make_club()
    make_invite(club, people, "outsider")
    other = User.objects.create_user("zelda", first_name="Zelda", last_name="Fitz")
    invite(club, people["president"], other)
    html = manage_html(client, club, people["president"], "?iq=zel")
    section = html.split('id="manage-invites"')[1].split("</details>")[0]
    assert "@zelda" in section and people["outsider"].username not in section
    none = manage_html(client, club, people["president"], "?iq=nobody").split(
        'id="manage-invites"'
    )[1]
    assert "No invites match." in none


def test_an_officer_without_member_rights_sees_no_invite_section(client):
    club, people = make_club()
    make_invite(club, people)
    html = manage_html(client, club, people["officer"])
    assert 'id="manage-invites"' not in html and "club_invite" not in html


def test_the_form_says_invite(client):
    club, people = make_club()
    html = manage_html(client, club, people["president"])
    assert ">Invite</button>" in html and "Invite a student:" in html
    assert "Add member" not in html and "Add a member" not in html


# --- what the invited student sees -------------------------------------------------------------


def test_the_club_page_offers_accept_and_decline_to_the_invited_student(client):
    club, people = make_club()
    row = make_invite(club, people)
    html = manage_html(client, club, people["outsider"])
    assert reverse("club_invite_accept", args=[club.pk, row.pk]) in html
    assert reverse("club_invite_decline", args=[club.pk, row.pk]) in html
    assert "You're invited" in html and "Request to join" not in html


def test_others_do_not_see_the_invite_buttons(client):
    club, people = make_club()
    row = make_invite(club, people)
    html = manage_html(client, club, people["member"])
    assert reverse("club_invite_accept", args=[club.pk, row.pk]) not in html


def test_accepting_through_the_page_joins_and_says_so(client):
    club, people = make_club()
    row = make_invite(club, people)
    client.force_login(people["outsider"])
    response = client.post(reverse("club_invite_accept", args=[club.pk, row.pk]), follow=True)
    assert f"You joined {club.name}." in response.content.decode()
    assert ClubMembership.objects.get(club=club, user=people["outsider"]).status == "active"


def test_a_refusal_is_shown_in_plain_words(client):
    club, people = make_club()
    row = make_invite(club, people)
    ClubInvite.objects.filter(pk=row.pk).update(created_at=timezone.now() - timedelta(days=20))
    client.force_login(people["outsider"])
    response = client.post(reverse("club_invite_accept", args=[club.pk, row.pk]), follow=True)
    assert INVITE_EXPIRED in response.content.decode()


def test_answering_needs_a_post_and_a_sign_in(client):
    club, people = make_club()
    row = make_invite(club, people)
    url = reverse("club_invite_accept", args=[club.pk, row.pk])
    assert client.post(url)["Location"].startswith("/accounts/login/")
    client.force_login(people["outsider"])
    client.get(url)  # a GET changes nothing
    row.refresh_from_db()
    assert row.status == "pending"


def test_the_notification_kinds_show_under_clubs():
    from resources.notifications import category_of

    assert category_of("club_invite") == "clubs" and category_of("club_invite_answer") == "clubs"


def test_refused_duplicate_attempts_do_not_use_up_the_hourly_limit():
    club, people = make_club()
    invite(club, people["president"], people["outsider"])
    for _ in range(INVITES_PER_HOUR + 5):
        with pytest.raises(ValidationError):
            invite(club, people["president"], people["outsider"])
    assert invite(club, people["president"], User.objects.create_user("fresh")).outcome == "invited"


def test_an_invite_cannot_be_cancelled_through_another_club():
    club, people = make_club()
    other_club, _ = make_club()
    ClubMembership.objects.create(
        user=people["president"],
        club=other_club,
        role=other_club.roles.get(rank=1),
        status=ClubMembership.Status.ACTIVE,
    )
    row = make_invite(club, people)
    with pytest.raises(ValidationError) as error:
        club_invites.cancel_invite(actor=people["president"], club=other_club, invite_id=row.pk)
    assert club_invites.INVITE_NOT_FOUND in error.value.messages
    row.refresh_from_db()
    assert row.status == "pending"


def test_the_cancel_and_invite_urls_are_forbidden_to_an_officer_without_member_rights(client):
    club, people = make_club()
    row = make_invite(club, people)
    client.force_login(people["officer"])
    assert client.post(reverse("club_invite_cancel", args=[club.pk, row.pk])).status_code == 403
    assert (
        client.post(
            reverse("club_invite_member", args=[club.pk]), {"username": people["member"].username}
        ).status_code
        == 403
    )
    row.refresh_from_db()
    assert row.status == "pending"

"""Phase 6 tasks 6–7: join requests, officer add, leave, and removal."""

from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.urls import reverse

from resources.clubs import (
    ALREADY_A_MEMBER,
    CANNOT_APPROVE_MEMBERS,
    CANNOT_MANAGE_MEMBERS,
    CANNOT_REMOVE_PRESIDENT,
    NO_PENDING_REQUEST,
    NOT_ACCEPTING_MEMBERS,
    add_member,
    approve_club,
    approve_join_request,
    decline_join_request,
    leave_club,
    register_club,
    remove_member,
    request_to_join,
    user_can_post_events,
    user_has_club_permission,
)
from resources.models import ClubInvite, ClubMembership


def _approved_club():
    user_model = get_user_model()
    president = user_model.objects.create_user(username="pres")
    site_admin = user_model.objects.create_user(username="siteadmin")
    club = register_club(user=president, name="Chess Club")
    approve_club(club, approved_by=site_admin)
    return club, president


@pytest.mark.django_db
def test_student_can_request_to_join_and_president_can_approve():
    club, president = _approved_club()
    student = get_user_model().objects.create_user(username="alex")

    request = request_to_join(user=student, club=club)
    assert request.status == ClubMembership.Status.REQUESTED
    assert request.role_id is None

    approved = approve_join_request(actor=president, club=club, user=student)
    assert approved.status == ClubMembership.Status.ACTIVE
    assert approved.role.title == "Member"
    assert user_can_post_events(student, club) is False


@pytest.mark.django_db
def test_officer_with_manage_flag_can_add_member_directly():
    club, president = _approved_club()
    student = get_user_model().objects.create_user(username="alex")

    membership = add_member(actor=president, club=club, user=student)
    assert membership.status == ClubMembership.Status.ACTIVE
    assert membership.role.title == "Member"
    assert ClubMembership.objects.filter(user=student, club=club).count() == 1


@pytest.mark.django_db
def test_rank_three_officer_cannot_add_or_approve_without_flags():
    club, president = _approved_club()
    officer_user = get_user_model().objects.create_user(username="officer")
    student = get_user_model().objects.create_user(username="alex")
    officer_role = club.roles.get(rank=3)
    ClubMembership.objects.create(
        user=officer_user,
        club=club,
        role=officer_role,
        status=ClubMembership.Status.ACTIVE,
    )
    request_to_join(user=student, club=club)

    assert user_has_club_permission(officer_user, club, "can_manage_members") is False
    assert user_has_club_permission(officer_user, club, "can_approve_members") is False
    with pytest.raises(ValidationError) as add_err:
        add_member(actor=officer_user, club=club, user=student)
    assert CANNOT_MANAGE_MEMBERS in add_err.value.messages
    with pytest.raises(ValidationError) as approve_err:
        approve_join_request(actor=officer_user, club=club, user=student)
    assert CANNOT_APPROVE_MEMBERS in approve_err.value.messages


@pytest.mark.django_db
def test_president_can_approve_when_nobody_else_holds_the_flag():
    """Fallback: strip the president's flag; they may still approve."""
    club, president = _approved_club()
    student = get_user_model().objects.create_user(username="alex")
    president_role = club.roles.get(rank=1)
    president_role.can_approve_members = False
    president_role.can_manage_members = False
    president_role.save()

    request_to_join(user=student, club=club)
    assert user_has_club_permission(president, club, "can_approve_members") is True
    approve_join_request(actor=president, club=club, user=student)
    assert (
        ClubMembership.objects.get(user=student, club=club).status == ClubMembership.Status.ACTIVE
    )


@pytest.mark.django_db
def test_member_can_leave_and_may_request_again():
    club, president = _approved_club()
    student = get_user_model().objects.create_user(username="alex")
    add_member(actor=president, club=club, user=student)

    left = leave_club(user=student, club=club)
    assert left.status == ClubMembership.Status.REMOVED
    assert left.role_id is None
    assert ClubMembership.objects.filter(user=student, club=club).count() == 1

    again = request_to_join(user=student, club=club)
    assert again.status == ClubMembership.Status.REQUESTED
    assert again.pk == left.pk


@pytest.mark.django_db
def test_officer_with_manage_flag_can_remove_a_member():
    club, president = _approved_club()
    student = get_user_model().objects.create_user(username="alex")
    add_member(actor=president, club=club, user=student)

    removed = remove_member(actor=president, club=club, user=student)
    assert removed.status == ClubMembership.Status.REMOVED
    assert user_can_post_events(student, club) is False


@pytest.mark.django_db
def test_removed_member_gets_a_notification_but_a_member_who_leaves_does_not():
    """Plan type club_removed (07-pwa-and-phase6-plan.md line 931). Only an
    officer-initiated removal notifies — a member who leaves voluntarily
    already knows, so leave_club doesn't."""
    from resources.models import Notification

    club, president = _approved_club()
    removed_by_officer = get_user_model().objects.create_user(username="alex")
    leaves_on_own = get_user_model().objects.create_user(username="sam")
    add_member(actor=president, club=club, user=removed_by_officer)
    add_member(actor=president, club=club, user=leaves_on_own)

    remove_member(actor=president, club=club, user=removed_by_officer)
    leave_club(user=leaves_on_own, club=club)

    notification = Notification.objects.get(user=removed_by_officer)
    assert notification.type == "club_removed"
    assert notification.message == f"You were removed from {club.name}."
    assert not Notification.objects.filter(user=leaves_on_own).exists()


@pytest.mark.django_db
def test_president_cannot_be_removed_by_an_officer():
    club, president = _approved_club()
    other = get_user_model().objects.create_user(username="alex")
    add_member(actor=president, club=club, user=other)
    member = ClubMembership.objects.get(user=other, club=club)
    member.role = club.roles.get(rank=2)
    member.save()
    with pytest.raises(ValidationError) as remove_err:
        remove_member(actor=other, club=club, user=president)
    assert CANNOT_REMOVE_PRESIDENT in remove_err.value.messages
    assert (
        ClubMembership.objects.get(user=president, club=club).status == ClubMembership.Status.ACTIVE
    )


@pytest.mark.django_db
def test_cannot_join_a_pending_club():
    president = get_user_model().objects.create_user(username="pres")
    club = register_club(user=president, name="Pending Org")
    student = get_user_model().objects.create_user(username="alex")
    with pytest.raises(ValidationError) as err:
        request_to_join(user=student, club=club)
    assert NOT_ACCEPTING_MEMBERS in err.value.messages


@pytest.mark.django_db
def test_cannot_add_the_same_active_member_twice():
    club, president = _approved_club()
    student = get_user_model().objects.create_user(username="alex")
    add_member(actor=president, club=club, user=student)
    with pytest.raises(ValidationError) as err:
        add_member(actor=president, club=club, user=student)
    assert ALREADY_A_MEMBER in err.value.messages


@pytest.mark.django_db
def test_club_detail_join_and_leave_views(client):
    club, president = _approved_club()
    student = get_user_model().objects.create_user(username="alex")

    assert client.get(reverse("club_detail", args=[club.pk])).status_code == 200

    client.force_login(student)
    join = client.post(reverse("club_join", args=[club.pk]))
    assert join.status_code == 302
    assert (
        ClubMembership.objects.get(user=student, club=club).status
        == ClubMembership.Status.REQUESTED
    )

    client.force_login(president)
    approve = client.post(reverse("club_approve_member", args=[club.pk, student.pk]))
    assert approve.status_code == 302
    assert (
        ClubMembership.objects.get(user=student, club=club).status == ClubMembership.Status.ACTIVE
    )

    client.force_login(student)
    left = client.post(reverse("club_leave", args=[club.pk]))
    assert left.status_code == 302
    assert (
        ClubMembership.objects.get(user=student, club=club).status == ClubMembership.Status.REMOVED
    )


@pytest.mark.django_db
def test_club_invite_member_view_uses_username(client):
    club, president = _approved_club()
    student = get_user_model().objects.create_user(username="alex")
    client.force_login(president)
    response = client.post(reverse("club_invite_member", args=[club.pk]), {"username": "alex"})
    assert response.status_code == 302
    # Inviting does not add them: they join when they accept.
    assert not ClubMembership.objects.filter(user=student, club=club).exists()
    assert ClubInvite.objects.get(invited_user=student, club=club).status == "pending"


@pytest.mark.django_db
def test_pending_club_has_no_public_detail_page(client):
    president = get_user_model().objects.create_user(username="pres")
    club = register_club(user=president, name="Hidden Org")
    response = client.get(reverse("club_detail", args=[club.pk]))
    assert response.status_code == 404


# --- Regression coverage: race conditions and the decline/withdraw paths
# flagged in docs/pipeline/group-b-plus-d/05-phase6-join-leave-and-login-bug-report.md


@pytest.mark.django_db
def test_request_to_join_race_is_reported_as_already_a_member_not_a_crash():
    """Simulates two requests racing the pre-insert existence check: the
    unique (user, club) constraint still blocks the second insert, and
    request_to_join must report it the normal way, not let an
    IntegrityError escape uncaught."""
    club, president = _approved_club()
    student = get_user_model().objects.create_user(username="alex")
    add_member(actor=president, club=club, user=student)

    with patch("resources.clubs.ClubMembership.objects.filter") as mock_filter:
        mock_filter.return_value.first.return_value = None
        with pytest.raises(ValidationError) as err:
            request_to_join(user=student, club=club)

    assert ALREADY_A_MEMBER in err.value.messages
    assert ClubMembership.objects.filter(user=student, club=club).count() == 1


@pytest.mark.django_db
def test_add_member_race_is_reported_as_already_a_member_not_a_crash():
    """Same race, triggered from the officer side: two officers adding the
    same student at once."""
    club, president = _approved_club()
    student = get_user_model().objects.create_user(username="alex")
    add_member(actor=president, club=club, user=student)

    with patch("resources.clubs.ClubMembership.objects.filter") as mock_filter:
        mock_filter.return_value.first.return_value = None
        with pytest.raises(ValidationError) as err:
            add_member(actor=president, club=club, user=student)

    assert ALREADY_A_MEMBER in err.value.messages
    assert ClubMembership.objects.filter(user=student, club=club).count() == 1


@pytest.mark.django_db
def test_member_can_withdraw_a_pending_join_request():
    club, president = _approved_club()
    student = get_user_model().objects.create_user(username="alex")
    request_to_join(user=student, club=club)

    withdrawn = leave_club(user=student, club=club)

    assert withdrawn.status == ClubMembership.Status.REMOVED
    assert withdrawn.role_id is None
    assert ClubMembership.objects.filter(user=student, club=club).count() == 1


@pytest.mark.django_db
def test_officer_can_decline_a_pending_join_request():
    club, president = _approved_club()
    student = get_user_model().objects.create_user(username="alex")
    request_to_join(user=student, club=club)

    declined = decline_join_request(actor=president, club=club, user=student)

    assert declined.status == ClubMembership.Status.REMOVED
    # A declined student can request again rather than being stuck forever.
    again = request_to_join(user=student, club=club)
    assert again.status == ClubMembership.Status.REQUESTED


@pytest.mark.django_db
def test_decline_requires_can_approve_members_permission():
    club, president = _approved_club()
    student = get_user_model().objects.create_user(username="alex")
    bystander = get_user_model().objects.create_user(username="bystander")
    request_to_join(user=student, club=club)

    with pytest.raises(ValidationError) as err:
        decline_join_request(actor=bystander, club=club, user=student)
    assert CANNOT_APPROVE_MEMBERS in err.value.messages


@pytest.mark.django_db
def test_decline_with_no_pending_request_is_refused():
    club, president = _approved_club()
    student = get_user_model().objects.create_user(username="alex")

    with pytest.raises(ValidationError) as err:
        decline_join_request(actor=president, club=club, user=student)
    assert NO_PENDING_REQUEST in err.value.messages


@pytest.mark.django_db
def test_club_detail_withdraw_and_reject_views(client):
    club, president = _approved_club()
    student = get_user_model().objects.create_user(username="alex")

    client.force_login(student)
    client.post(reverse("club_join", args=[club.pk]))
    withdraw = client.post(reverse("club_leave", args=[club.pk]))
    assert withdraw.status_code == 302
    assert (
        ClubMembership.objects.get(user=student, club=club).status == ClubMembership.Status.REMOVED
    )

    client.post(reverse("club_join", args=[club.pk]))
    client.force_login(president)
    reject = client.post(reverse("club_decline_member", args=[club.pk, student.pk]))
    assert reject.status_code == 302
    assert (
        ClubMembership.objects.get(user=student, club=club).status == ClubMembership.Status.REMOVED
    )

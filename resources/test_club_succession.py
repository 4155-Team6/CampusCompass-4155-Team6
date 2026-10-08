"""Phase 6 Task 8: voluntary transfer, succession, and admin force-transfer."""

import threading

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connection
from django.urls import reverse

from resources.clubs import (
    CANNOT_REMOVE_PRESIDENT,
    NOT_THE_NOMINEE,
    NOT_THE_PRESIDENT,
    accept_nomination,
    add_member,
    approve_club,
    force_transfer_presidency,
    leave_club,
    pass_nomination,
    register_club,
    remove_member,
    transfer_presidency,
)
from resources.models import ClubMembership, Notification


def _approved_club():
    user_model = get_user_model()
    president = user_model.objects.create_user(username="pres")
    site_admin = user_model.objects.create_user(username="siteadmin", is_staff=True)
    club = register_club(user=president, name="Chess Club")
    approve_club(club, approved_by=site_admin)
    return club, president, site_admin


def _add_ranked(club, president, username, rank):
    user = get_user_model().objects.create_user(username=username)
    add_member(actor=president, club=club, user=user, role=club.roles.get(rank=rank))
    return user


@pytest.mark.django_db
def test_voluntary_transfer_leaves_outgoing_president_as_plain_member():
    club, president, _admin = _approved_club()
    vice = _add_ranked(club, president, "vice", 2)

    transfer_presidency(actor=president, club=club, user=vice)
    club.refresh_from_db()

    outgoing = ClubMembership.objects.get(user=president, club=club)
    incoming = ClubMembership.objects.get(user=vice, club=club)
    assert outgoing.status == ClubMembership.Status.ACTIVE
    assert outgoing.role.rank == 5
    assert incoming.role.rank == 1
    assert club.awaiting_president_confirmation is False
    assert club.nominated_president_id is None


@pytest.mark.django_db
def test_only_the_president_can_transfer():
    club, president, _admin = _approved_club()
    vice = _add_ranked(club, president, "vice", 2)
    member = _add_ranked(club, president, "member", 5)
    with pytest.raises(ValidationError) as err:
        transfer_presidency(actor=vice, club=club, user=member)
    assert NOT_THE_PRESIDENT in err.value.messages


@pytest.mark.django_db
def test_president_leave_nominates_next_rank_and_notifies():
    club, president, _admin = _approved_club()
    vice = _add_ranked(club, president, "vice", 2)
    _add_ranked(club, president, "officer", 3)

    left = leave_club(user=president, club=club)
    club.refresh_from_db()

    assert left.status == ClubMembership.Status.REMOVED
    assert left.role_id is None
    assert club.awaiting_president_confirmation is True
    assert club.nominated_president_id == vice.id
    notice = Notification.objects.get(user=vice)
    assert notice.type == "club"
    assert "Chess Club" in notice.message
    assert ClubMembership.objects.get(user=vice, club=club).role.rank == 2


@pytest.mark.django_db
def test_accept_nomination_makes_nominee_president_and_clears_the_flag():
    club, president, _admin = _approved_club()
    vice = _add_ranked(club, president, "vice", 2)
    leave_club(user=president, club=club)

    accept_nomination(user=vice, club=club)
    club.refresh_from_db()

    assert ClubMembership.objects.get(user=vice, club=club).role.rank == 1
    assert club.awaiting_president_confirmation is False
    assert club.nominated_president_id is None


@pytest.mark.django_db
def test_pass_nomination_notifies_the_chosen_member():
    club, president, _admin = _approved_club()
    vice = _add_ranked(club, president, "vice", 2)
    officer = _add_ranked(club, president, "officer", 3)
    leave_club(user=president, club=club)

    pass_nomination(user=vice, club=club, to_user=officer)
    club.refresh_from_db()

    assert club.awaiting_president_confirmation is True
    assert club.nominated_president_id == officer.id
    assert Notification.objects.filter(user=officer, type="club").exists()
    assert ClubMembership.objects.get(user=vice, club=club).role.rank == 2


@pytest.mark.django_db
def test_non_nominee_cannot_accept_or_pass():
    club, president, _admin = _approved_club()
    vice = _add_ranked(club, president, "vice", 2)
    officer = _add_ranked(club, president, "officer", 3)
    leave_club(user=president, club=club)
    with pytest.raises(ValidationError) as err:
        accept_nomination(user=officer, club=club)
    assert NOT_THE_NOMINEE in err.value.messages
    with pytest.raises(ValidationError) as pass_err:
        pass_nomination(user=officer, club=club, to_user=vice)
    assert NOT_THE_NOMINEE in pass_err.value.messages


@pytest.mark.django_db
def test_leave_with_no_ranked_member_left_awaits_admin():
    club, president, admin = _approved_club()
    leave_club(user=president, club=club)
    club.refresh_from_db()
    assert club.awaiting_president_confirmation is True
    assert club.nominated_president_id is None
    assert Notification.objects.count() == 0

    outsider = get_user_model().objects.create_user(username="newpres")
    force_transfer_presidency(club=club, user=outsider, actor=admin)
    club.refresh_from_db()
    membership = ClubMembership.objects.get(user=outsider, club=club)
    assert membership.status == ClubMembership.Status.ACTIVE
    assert membership.role.rank == 1
    assert club.awaiting_president_confirmation is False


@pytest.mark.django_db
def test_officers_still_cannot_remove_the_president():
    club, president, _admin = _approved_club()
    vice = _add_ranked(club, president, "vice", 2)
    with pytest.raises(ValidationError) as err:
        remove_member(actor=vice, club=club, user=president)
    assert CANNOT_REMOVE_PRESIDENT in err.value.messages


@pytest.mark.django_db
def test_transfer_and_succession_views(client):
    club, president, admin = _approved_club()
    vice = _add_ranked(club, president, "vice", 2)
    officer = _add_ranked(club, president, "officer", 3)

    client.force_login(president)
    page = client.get(reverse("club_transfer", args=[club.pk]))
    assert page.status_code == 200
    assert f'action="{reverse("club_transfer_submit", args=[club.pk])}"' in page.content.decode()

    posted = client.post(
        reverse("club_transfer_submit", args=[club.pk]),
        {"new_president": vice.pk},
    )
    assert posted.status_code == 302
    assert ClubMembership.objects.get(user=vice, club=club).role.rank == 1
    assert ClubMembership.objects.get(user=president, club=club).role.rank == 5

    client.force_login(vice)
    leave_club(user=vice, club=club)
    club.refresh_from_db()
    assert club.nominated_president_id == officer.id

    client.force_login(officer)
    detail = client.get(reverse("club_detail", args=[club.pk])).content.decode()
    assert "Awaiting a new president" in detail
    assert reverse("club_accept_nomination", args=[club.pk]) in detail

    accept = client.post(reverse("club_accept_nomination", args=[club.pk]))
    assert accept.status_code == 302
    assert ClubMembership.objects.get(user=officer, club=club).role.rank == 1


@pytest.mark.django_db(transaction=True)
def test_concurrent_presidency_transfers_never_leave_two_presidents():
    """BUG-12 (docs/pipeline/group-b-plus-d/08-succession-bug-report.md):
    without select_for_update, two requests racing to transfer the same
    club's presidency could both read the outgoing president as still
    rank-1 and both commit, leaving two simultaneously-active "presidents".
    Real threads + a Barrier force both transfer_presidency calls to reach
    the row lock at the same moment, so this only passes if the lock
    actually serializes them: one call must win, and the other must see
    fresh state and fail with NOT_THE_PRESIDENT rather than also succeeding.
    """
    club, president, _admin = _approved_club()
    first_successor = _add_ranked(club, president, "vice-a", 2)
    second_successor = _add_ranked(club, president, "vice-b", 3)

    barrier = threading.Barrier(2)
    outcomes = {}

    def attempt(key, user):
        try:
            barrier.wait(timeout=5)
            transfer_presidency(actor=president, club=club, user=user)
            outcomes[key] = "succeeded"
        except ValidationError as error:
            outcomes[key] = error
        finally:
            connection.close()

    threads = [
        threading.Thread(target=attempt, args=("a", first_successor)),
        threading.Thread(target=attempt, args=("b", second_successor)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)

    assert set(outcomes) == {"a", "b"}
    successes = [key for key, outcome in outcomes.items() if outcome == "succeeded"]
    failures = [key for key, outcome in outcomes.items() if outcome != "succeeded"]
    assert len(successes) == 1, outcomes
    assert len(failures) == 1
    assert NOT_THE_PRESIDENT in str(outcomes[failures[0]])

    presidents = ClubMembership.objects.filter(
        club=club, status=ClubMembership.Status.ACTIVE, role__rank=1
    )
    assert presidents.count() == 1
    winner = first_successor if successes[0] == "a" else second_successor
    assert presidents.get().user == winner

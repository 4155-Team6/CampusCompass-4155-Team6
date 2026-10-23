"""Phase 20l: the My clubs chip counts (resources.my_clubs.filter_counts) on their own, fast."""

import pytest

from resources import my_clubs
from resources.models import ClubMembership
from resources.test_phase19i_my_clubs import join_as, make_club, make_user

pytestmark = pytest.mark.django_db


@pytest.fixture
def me():
    return make_user("me")


def test_a_request_or_removal_that_still_names_a_leader_role_is_not_a_leader(me):
    pending, _ = make_club("Asking")
    gone, _ = make_club("Gone")
    officer = pending.roles.get(title="Officer")
    ClubMembership.objects.create(user=me, club=pending, role=officer, status="requested")
    ClubMembership.objects.create(
        user=me, club=gone, role=gone.roles.get(title="Officer"), status="removed"
    )
    counts = my_clubs.filter_counts(me)
    assert (counts["all"], counts["lead"], counts["member"], counts["pending"]) == (2, 0, 0, 1)


def test_other_peoples_memberships_never_change_my_counts(me):
    join_as(make_user("other"), "Theirs", "President")
    join_as(me, "Mine", "Member")
    counts = my_clubs.filter_counts(me)
    assert (counts["all"], counts["lead"], counts["member"], counts["pending"]) == (1, 0, 1, 0)

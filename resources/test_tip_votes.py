"""Phase 10 Group A, Task 3 — voting and the resolution rule
(resources.tips.cast_vote/_apply_resolution/_extend_expiry/reactivate_tip).

In its own file (not appended to tests.py or test_phase5_backend.py) for the
same end-of-file-conflict reason test_pwa.py and test_club_membership.py are.
Model-level TipVote coverage (uniqueness, cascades) lives in
test_phase5_models.py; this file covers the business logic built on top.
"""

import threading
from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connection
from django.utils import timezone

from resources.models import Resource, Tip, TipVote
from resources.tips import (
    TIP_RESOLVE_THRESHOLD,
    cast_vote,
    create_tip,
    reactivate_tip,
)


def _user(username="voter"):
    return get_user_model().objects.create_user(username=username)


def _resource(name="Vending machine"):
    return Resource.objects.create(
        name=name,
        latitude=Decimal("35.306000"),
        longitude=Decimal("-80.733000"),
    )


def _tip(author=None, **overrides):
    author = author or _user("author")
    fields = {
        "user": author,
        "tip_type": "availability",
        "resource": _resource(),
        "availability_signal": "full",
    }
    fields.update(overrides)
    return create_tip(**fields)


# --- cast_vote: basic behaviour ---------------------------------------------


@pytest.mark.django_db
def test_cast_vote_creates_a_vote():
    tip = _tip()
    voter = _user()

    vote = cast_vote(user=voter, tip=tip, kind="confirm")

    assert vote.user == voter
    assert vote.tip == tip
    assert vote.kind == "confirm"


@pytest.mark.django_db
def test_cast_vote_rejects_an_unknown_kind():
    tip = _tip()
    with pytest.raises(ValidationError):
        cast_vote(user=_user(), tip=tip, kind="bogus")
    assert TipVote.objects.count() == 0


@pytest.mark.django_db
def test_a_second_vote_from_the_same_user_replaces_the_first_not_adds_a_row():
    tip = _tip()
    voter = _user()
    cast_vote(user=voter, tip=tip, kind="resolved")

    cast_vote(user=voter, tip=tip, kind="confirm")

    assert TipVote.objects.filter(user=voter, tip=tip).count() == 1
    assert TipVote.objects.get(user=voter, tip=tip).kind == "confirm"


@pytest.mark.django_db
def test_cast_vote_rejects_voting_on_an_already_resolved_tip():
    tip = _tip()
    tip.status = Tip.Status.RESOLVED
    tip.save(update_fields=["status"])

    with pytest.raises(ValidationError):
        cast_vote(user=_user(), tip=tip, kind="confirm")
    assert TipVote.objects.count() == 0


@pytest.mark.django_db
def test_cast_vote_rejects_voting_on_an_expired_tip():
    tip = _tip()
    Tip.objects.filter(pk=tip.pk).update(expires_at=timezone.now() - timedelta(hours=1))
    tip.refresh_from_db()

    with pytest.raises(ValidationError):
        cast_vote(user=_user(), tip=tip, kind="resolved")
    assert TipVote.objects.count() == 0


# --- resolution rule ---------------------------------------------------------


@pytest.mark.django_db
def test_the_authors_own_resolved_vote_closes_the_tip_immediately():
    author = _user("author")
    tip = _tip(author=author)

    cast_vote(user=author, tip=tip, kind="resolved")

    tip.refresh_from_db()
    assert tip.status == Tip.Status.RESOLVED


@pytest.mark.django_db
def test_nine_distinct_non_author_resolved_votes_leave_the_tip_active():
    tip = _tip()
    for i in range(TIP_RESOLVE_THRESHOLD - 1):
        cast_vote(user=_user(f"voter-{i}"), tip=tip, kind="resolved")

    tip.refresh_from_db()
    assert tip.status == Tip.Status.ACTIVE


@pytest.mark.django_db
def test_the_tenth_distinct_non_author_resolved_vote_closes_the_tip():
    tip = _tip()
    for i in range(TIP_RESOLVE_THRESHOLD):
        cast_vote(user=_user(f"voter-{i}"), tip=tip, kind="resolved")

    tip.refresh_from_db()
    assert tip.status == Tip.Status.RESOLVED


@pytest.mark.django_db
def test_a_repeat_resolved_vote_from_the_same_user_does_not_double_count():
    tip = _tip()
    voter = _user()
    cast_vote(user=voter, tip=tip, kind="resolved")
    # 1 (voter) + (threshold - 2) others = threshold - 1 distinct, one short
    # of resolving — re-voting from `voter` below must add nothing new.
    for i in range(TIP_RESOLVE_THRESHOLD - 2):
        cast_vote(user=_user(f"voter-{i}"), tip=tip, kind="resolved")
    cast_vote(user=voter, tip=tip, kind="resolved")

    tip.refresh_from_db()
    assert tip.status == Tip.Status.ACTIVE  # still only threshold - 1 distinct voters
    assert TipVote.objects.filter(tip=tip, kind="resolved").count() == TIP_RESOLVE_THRESHOLD - 1


@pytest.mark.django_db
def test_switching_a_vote_from_resolved_to_confirm_removes_it_from_the_resolved_count():
    tip = _tip()
    switcher = _user("switcher")
    cast_vote(user=switcher, tip=tip, kind="resolved")
    for i in range(TIP_RESOLVE_THRESHOLD - 2):
        cast_vote(user=_user(f"voter-{i}"), tip=tip, kind="resolved")
    # 9 distinct resolved voters total (switcher + 8 others) — one vote short.
    cast_vote(user=switcher, tip=tip, kind="confirm")  # switcher withdraws their resolved vote

    # Now only 8 distinct resolved voters remain — well short of the threshold.
    tip.refresh_from_db()
    assert tip.status == Tip.Status.ACTIVE
    assert (
        TipVote.objects.filter(tip=tip, kind="resolved").exclude(user=switcher).count()
        == TIP_RESOLVE_THRESHOLD - 2
    )


# --- confirm extends expiry ---------------------------------------------------


@pytest.mark.django_db
def test_confirm_on_an_availability_tip_extends_expiry_by_thirty_minutes():
    tip = _tip(tip_type="availability", availability_signal="full")
    one_hour_left = timezone.now() + timedelta(hours=1)
    Tip.objects.filter(pk=tip.pk).update(expires_at=one_hour_left)
    tip.refresh_from_db()

    cast_vote(user=_user(), tip=tip, kind="confirm")

    tip.refresh_from_db()
    expected = one_hour_left + timedelta(minutes=30)
    assert abs((tip.expires_at - expected).total_seconds()) < 2


@pytest.mark.django_db
def test_confirm_on_a_recommendation_tip_is_a_no_op_on_expiry():
    author = _user("author")
    tip = create_tip(user=author, tip_type="recommendation", resource=_resource())
    assert tip.expires_at is None

    cast_vote(user=_user(), tip=tip, kind="confirm")

    tip.refresh_from_db()
    assert tip.expires_at is None


@pytest.mark.django_db
def test_a_resolved_vote_never_also_extends_expiry():
    tip = _tip()
    original_expiry = tip.expires_at

    cast_vote(user=_user(), tip=tip, kind="resolved")

    tip.refresh_from_db()
    assert tip.expires_at == original_expiry


# --- reactivate_tip ------------------------------------------------------------


@pytest.mark.django_db
def test_reactivate_tip_by_the_author_resets_status_and_expiry():
    author = _user("author")
    tip = _tip(author=author)
    tip.status = Tip.Status.RESOLVED
    tip.expires_at = timezone.now() - timedelta(days=30)  # stale
    tip.save(update_fields=["status", "expires_at"])

    reactivated = reactivate_tip(actor=author, tip=tip)

    assert reactivated.status == Tip.Status.ACTIVE
    assert reactivated.expires_at > timezone.now()


@pytest.mark.django_db
def test_reactivate_tip_by_a_staff_user_also_works():
    tip = _tip()
    tip.status = Tip.Status.RESOLVED
    tip.save(update_fields=["status"])
    staff = get_user_model().objects.create_user(username="staffer", is_staff=True)

    reactivated = reactivate_tip(actor=staff, tip=tip)

    assert reactivated.status == Tip.Status.ACTIVE


@pytest.mark.django_db
def test_reactivate_tip_by_anyone_else_is_rejected():
    tip = _tip()
    tip.status = Tip.Status.RESOLVED
    tip.save(update_fields=["status"])
    outsider = _user("outsider")

    with pytest.raises(ValidationError):
        reactivate_tip(actor=outsider, tip=tip)
    tip.refresh_from_db()
    assert tip.status == Tip.Status.RESOLVED


@pytest.mark.django_db
def test_reactivate_tip_on_a_tip_that_is_not_resolved_is_rejected():
    author = _user("author")
    tip = _tip(author=author)  # still active

    with pytest.raises(ValidationError):
        reactivate_tip(actor=author, tip=tip)


# --- concurrency: the resolution threshold must not be oversold ------------


@pytest.mark.django_db(transaction=True)
def test_concurrent_resolved_votes_resolve_the_tip_exactly_once():
    """Same reasoning as test_club_succession.py's BUG-12 regression test
    and test_events.py's last-seat race test: without select_for_update on
    the Tip row, the 10th and 11th distinct resolved voters could both read
    "9 others" at the same moment and both miss closing the tip. Nine
    voters cast sequentially first (uncontested setup), then the 10th and
    11th race via real threads + a Barrier, forcing both cast_vote calls to
    reach the row lock at the same moment — this only passes if the lock
    actually serializes them.
    """
    tip = _tip()
    for i in range(TIP_RESOLVE_THRESHOLD - 1):
        cast_vote(user=_user(f"setup-{i}"), tip=tip, kind="resolved")
    tenth = _user("racer-a")
    eleventh = _user("racer-b")

    barrier = threading.Barrier(2)
    outcomes = {}

    def attempt(key, user):
        try:
            barrier.wait(timeout=5)
            vote = cast_vote(user=user, tip=tip, kind="resolved")
            outcomes[key] = vote.kind
        except ValidationError as error:
            outcomes[key] = error
        finally:
            connection.close()

    threads = [
        threading.Thread(target=attempt, args=("a", tenth)),
        threading.Thread(target=attempt, args=("b", eleventh)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)

    # Both threads reach the lock; the lock serializes them, so one commits
    # as the 10th distinct voter and resolves the tip, and the other's
    # cast_vote re-checks tip.status after acquiring the lock and correctly
    # refuses — a vote cast on an already-resolved tip changes nothing,
    # exactly like the sequential case does. "Exactly once" means the tip
    # resolves exactly once, not that both racers' votes land.
    assert set(outcomes) == {"a", "b"}
    results = list(outcomes.values())
    assert sum(1 for r in results if r == "resolved") == 1
    assert sum(1 for r in results if isinstance(r, ValidationError)) == 1
    tip.refresh_from_db()
    assert tip.status == Tip.Status.RESOLVED
    assert (
        TipVote.objects.filter(tip=tip, kind="resolved").exclude(user_id=tip.user_id).count()
        == TIP_RESOLVE_THRESHOLD
    )

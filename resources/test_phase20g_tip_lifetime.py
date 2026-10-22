"""Phase 20g: tip lifetime. One table (TIP_LIFETIMES) holds each type's default lifetime, what a
confirm adds, and a hard maximum from created_at. A user's confirm extends a tip at most once
(TipVote.extended_expiry), and never past the cap; after it the tip expires."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from resources.models import Building, Tip, TipVote
from resources.tip_display import tips_by_place, tips_for_page
from resources.tips import (
    CLEAR_VOTE,
    TIP_CONFIRM_EXTENSION,
    TIP_DEFAULT_LIFETIME,
    TIP_LIFETIMES,
    TIP_MAX_LIFETIME,
    cast_vote,
    create_tip,
    is_expired,
)

pytestmark = pytest.mark.django_db
User = get_user_model()
H = timedelta(hours=1)
NOW = timezone.now().replace(microsecond=0)


@pytest.fixture(autouse=True)
def frozen(monkeypatch):
    monkeypatch.setattr(timezone, "now", lambda: NOW)


@pytest.fixture
def building():
    return Building.objects.create(
        name="Lifehall", campus_number="9", latitude=Decimal("35.3"), longitude=Decimal("-80.7")
    )


def make_tip(building, tip_type, *, age=timedelta(0), expires_in=None):
    """A tip created ``age`` ago that expires ``expires_in`` from now (None = never)."""
    tip = Tip.objects.create(
        user=User.objects.create_user(f"author-{Tip.objects.count()}-{tip_type}"),
        building=building,
        tip_type=tip_type,
        availability_signal="moderate" if tip_type == "availability" else None,
        text="x",
    )
    Tip.objects.filter(pk=tip.pk).update(
        created_at=NOW - age, expires_at=None if expires_in is None else NOW + expires_in
    )
    tip.refresh_from_db()
    return tip


def voter(name="v"):
    return User.objects.create_user(f"{name}-{User.objects.count()}")


# --- the table ------------------------------------------------------------------------------------


def test_the_table_holds_the_specified_numbers():
    t = Tip.TipType
    assert TIP_CONFIRM_EXTENSION == {
        t.ISSUE: timedelta(hours=24),
        t.ACCESSIBILITY: timedelta(hours=24),
        t.HEADS_UP: timedelta(hours=24),
        t.AVAILABILITY: timedelta(minutes=30),
        t.RECOMMENDATION: None,
    }
    assert TIP_MAX_LIFETIME == {
        t.AVAILABILITY: 6 * H,
        t.HEADS_UP: timedelta(days=3),
        t.ISSUE: timedelta(days=7),
        t.ACCESSIBILITY: timedelta(days=7),
        t.RECOMMENDATION: None,
    }
    assert set(TIP_LIFETIMES) == set(Tip.TipType.values)


def test_the_default_lifetimes_are_unchanged_and_never_exceed_the_cap():
    assert TIP_DEFAULT_LIFETIME[Tip.TipType.AVAILABILITY] == 3 * H
    assert TIP_DEFAULT_LIFETIME[Tip.TipType.ISSUE] == timedelta(days=4)
    for kind, rule in TIP_LIFETIMES.items():
        if rule.default is not None:
            assert rule.default <= rule.maximum, kind


# --- per-type extension ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "tip_type, extension",
    [
        ("issue", timedelta(hours=24)),
        ("accessibility", timedelta(hours=24)),
        ("heads_up", timedelta(hours=24)),
        ("availability", timedelta(minutes=30)),
    ],
)
def test_a_confirm_extends_each_type_by_its_amount(building, tip_type, extension):
    tip = make_tip(building, tip_type, age=H, expires_in=2 * H)
    before = tip.expires_at
    cast_vote(user=voter(), tip=tip, kind="confirm")
    tip.refresh_from_db()
    assert tip.expires_at - before == extension


def test_a_recommendation_never_changes(building):
    tip = make_tip(building, "recommendation")
    cast_vote(user=voter(), tip=tip, kind="confirm")
    tip.refresh_from_db()
    assert tip.expires_at is None


def test_a_tip_that_never_expires_stays_that_way(building):
    tip = make_tip(building, "issue", expires_in=None)
    cast_vote(user=voter(), tip=tip, kind="confirm")
    tip.refresh_from_db()
    assert tip.expires_at is None


# --- the cap -------------------------------------------------------------------------------------------


def test_a_confirm_cannot_push_past_created_at_plus_the_maximum(building):
    tip = make_tip(building, "availability", age=5 * H + timedelta(minutes=50), expires_in=H / 12)
    # created 5h50 ago: the cap is 10 minutes from now. 5 min left + 30 would be 35 minutes.
    cast_vote(user=voter(), tip=tip, kind="confirm")
    tip.refresh_from_db()
    assert tip.expires_at == tip.created_at + 6 * H == NOW + timedelta(minutes=10)


def test_the_formula_is_min_of_the_extended_expiry_and_the_cap(building):
    tip = make_tip(
        building, "issue", age=timedelta(days=6, hours=20), expires_in=timedelta(hours=2)
    )
    cast_vote(user=voter(), tip=tip, kind="confirm")  # +24h would be day 8: capped at day 7
    tip.refresh_from_db()
    assert tip.expires_at == tip.created_at + timedelta(days=7)


def test_extending_from_now_when_the_expiry_is_just_about_to_pass(building):
    tip = make_tip(building, "heads_up", age=H, expires_in=timedelta(minutes=1))
    cast_vote(user=voter(), tip=tip, kind="confirm")
    tip.refresh_from_db()
    assert tip.expires_at == NOW + timedelta(minutes=1) + timedelta(hours=24)


def test_many_users_confirming_stop_at_the_cap_and_the_tip_then_expires(building, monkeypatch):
    tip = make_tip(building, "availability", expires_in=3 * H)
    for i in range(20):
        cast_vote(user=voter(f"c{i}"), tip=tip, kind="confirm")
    tip.refresh_from_db()
    assert tip.expires_at == tip.created_at + 6 * H  # never beyond six hours from creation
    monkeypatch.setattr(timezone, "now", lambda: tip.created_at + 6 * H + timedelta(seconds=1))
    assert is_expired(tip)


def test_after_the_cap_a_new_tip_can_be_posted(building):
    old = make_tip(building, "availability", age=7 * H, expires_in=-1 * H)
    author = User.objects.create_user("poster")
    fresh = create_tip(
        user=author, tip_type="availability", building=building, availability_signal="full"
    )
    assert is_expired(old) and not is_expired(fresh)
    assert fresh in Tip.objects.active()


def test_a_confirm_never_shortens_an_author_chosen_longer_expiry(building):
    tip = make_tip(building, "availability", age=H, expires_in=timedelta(days=7))
    before = tip.expires_at
    cast_vote(user=voter(), tip=tip, kind="confirm")
    tip.refresh_from_db()
    assert tip.expires_at == before  # the cap limits what a confirm adds, it does not trim


# --- once per user -------------------------------------------------------------------------------------


def test_the_confirm_sets_the_flag_and_a_repeat_changes_nothing(building):
    tip = make_tip(building, "issue", age=H, expires_in=2 * H)
    me = voter()
    cast_vote(user=me, tip=tip, kind="confirm")
    tip.refresh_from_db()
    once = tip.expires_at
    assert TipVote.objects.get(user=me, tip=tip).extended_expiry is True
    cast_vote(user=me, tip=tip, kind="confirm")
    tip.refresh_from_db()
    assert tip.expires_at == once


def test_switching_votes_never_extends_again(building):
    tip = make_tip(building, "issue", age=H, expires_in=2 * H)
    me, start = voter(), tip.expires_at
    for kind in ("confirm", "resolved", "confirm", "resolved", "confirm"):
        cast_vote(user=me, tip=tip, kind=kind)
    tip.refresh_from_db()
    assert tip.expires_at - start == timedelta(hours=24)


def test_resolved_first_then_confirm_extends_once(building):
    tip = make_tip(building, "issue", age=H, expires_in=2 * H)
    me, start = voter(), tip.expires_at
    cast_vote(user=me, tip=tip, kind="resolved")
    tip.refresh_from_db()
    assert tip.expires_at == start and TipVote.objects.get(user=me).extended_expiry is False
    cast_vote(user=me, tip=tip, kind="confirm")
    cast_vote(user=me, tip=tip, kind="confirm")
    tip.refresh_from_db()
    assert tip.expires_at - start == timedelta(hours=24)


def test_clearing_and_re_confirming_never_extends_again(building):
    tip = make_tip(building, "issue", age=H, expires_in=2 * H)
    me, start = voter(), tip.expires_at
    for _ in range(3):
        cast_vote(user=me, tip=tip, kind="confirm")
        cast_vote(user=me, tip=tip, kind=CLEAR_VOTE)
    tip.refresh_from_db()
    assert tip.expires_at - start == timedelta(hours=24)
    row = TipVote.objects.get(user=me, tip=tip)
    assert row.kind == "cleared" and row.extended_expiry is True  # kept so it cannot be redone


def test_a_cleared_vote_that_never_extended_is_deleted(building):
    tip = make_tip(building, "issue", age=H, expires_in=2 * H)
    me = voter()
    cast_vote(user=me, tip=tip, kind="resolved")
    cast_vote(user=me, tip=tip, kind=CLEAR_VOTE)
    assert not TipVote.objects.filter(user=me, tip=tip).exists()


def test_a_cleared_row_counts_as_no_vote_everywhere(building):
    tip = make_tip(building, "issue", age=H, expires_in=2 * H)
    me = voter()
    cast_vote(user=me, tip=tip, kind="confirm")
    cast_vote(user=me, tip=tip, kind=CLEAR_VOTE)
    (row,) = tips_for_page(Tip.objects.filter(pk=tip.pk), viewer=me)
    assert (row.confirm_count, row.resolved_count, row.my_vote) == (0, 0, None)
    _by_building, _ = tips_by_place(viewer=me)
    entry = _by_building[building.pk][0]
    assert (entry["confirm_count"], entry["my_vote"]) == (0, None)


def test_different_users_each_extend_once_up_to_the_cap(building):
    tip = make_tip(building, "heads_up", age=H, expires_in=2 * H)
    start = tip.expires_at
    for i in range(2):
        cast_vote(user=voter(f"d{i}"), tip=tip, kind="confirm")
    tip.refresh_from_db()
    assert tip.expires_at - start == timedelta(hours=48)


def test_a_cleared_row_cannot_be_voted_as_a_kind(building):
    from django.core.exceptions import ValidationError

    tip = make_tip(building, "issue", age=H, expires_in=2 * H)
    with pytest.raises(ValidationError):
        cast_vote(user=voter(), tip=tip, kind="cleared")


def test_the_migration_marks_existing_confirms_as_already_extended():
    import importlib

    from django.apps import apps

    migration = importlib.import_module("resources.migrations.0027_tipvote_extended_expiry")
    tip = Tip.objects.create(
        user=User.objects.create_user("old-author"),
        building=Building.objects.create(
            name="Old", campus_number="1", latitude=Decimal("35.3"), longitude=Decimal("-80.7")
        ),
        tip_type="issue",
        text="x",
    )
    old_confirm = TipVote.objects.create(user=voter("old1"), tip=tip, kind="confirm")
    old_resolved = TipVote.objects.create(user=voter("old2"), tip=tip, kind="resolved")
    migration.mark_existing_confirms(apps, None)
    old_confirm.refresh_from_db()
    old_resolved.refresh_from_db()
    assert old_confirm.extended_expiry is True and old_resolved.extended_expiry is False

"""Phase 5 Tasks 2, 4, 8 — Tip, Favorite, Notification models.

In their own file (not appended to tests.py) for the same reason test_pwa.py
and test_club_membership.py are: it merges without an end-of-file conflict.
This file covers the models themselves only — the functions built on top
(create_tip/latest_signals, toggle_favorite/favorite_ids/favorites_for,
notify) have their own test files/sections (resources/test_phase5_backend.py,
resources/tests.py's "Phase 5B" section).
"""

from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError

from resources.models import Building, Favorite, Notification, Resource, Tip, TipVote
from resources.rate_limit import SubmissionLimitExceeded


def _user(username="tipper"):
    return get_user_model().objects.create_user(username=username)


def _resource(name="Vending machine"):
    return Resource.objects.create(
        name=name,
        latitude=Decimal("35.306000"),
        longitude=Decimal("-80.733000"),
    )


def _building(name="Atkins"):
    return Building.objects.create(
        name=name,
        campus_number="0004",
        latitude=Decimal("35.305808"),
        longitude=Decimal("-80.732184"),
        building_type="academic",
    )


# --- Tip (Phase 10 overhaul) --------------------------------------------


@pytest.mark.django_db
def test_tip_creation_and_default_ordering():
    resource = _resource()
    user = _user()
    older = Tip.objects.create(user=user, resource=resource, availability_signal="moderate")
    newer = Tip.objects.create(user=user, resource=resource, availability_signal="full")

    assert list(resource.tip_set.all()) == [newer, older]
    assert str(newer) == f"{user.username} on {resource.name}: Availability"


@pytest.mark.django_db
def test_tip_deleting_its_resource_or_user_cascades():
    resource = _resource()
    user = _user()
    tip = Tip.objects.create(user=user, resource=resource, availability_signal="empty")

    resource.delete()
    assert not Tip.objects.filter(pk=tip.pk).exists()

    resource = _resource(name="Another vending machine")
    tip = Tip.objects.create(user=user, resource=resource, availability_signal="empty")
    user.delete()
    assert not Tip.objects.filter(pk=tip.pk).exists()


@pytest.mark.django_db
def test_tip_deleting_its_building_cascades():
    """building CASCADEs the same way resource does (Tip's own docstring:
    deleting either parent a tip is attached to takes the tip with it,
    rather than risk a null/null row)."""
    building = _building()
    user = _user()
    tip = Tip.objects.create(user=user, building=building, tip_type="issue", text="door stuck")

    building.delete()

    assert not Tip.objects.filter(pk=tip.pk).exists()


@pytest.mark.django_db
def test_tip_shares_the_rate_limit_with_reports_and_club_registrations():
    """Tip.save wires into the same 25-per-7-days cap as Report and Club
    (resources/rate_limit.py's SUBMISSION_SOURCES), not a separate quota."""
    from resources.clubs import register_club

    resource = _resource()
    user = _user()
    for _ in range(24):
        Tip.objects.create(user=user, resource=resource, availability_signal="empty")
    # One slot left in the shared cap — a club registration should fill it.
    register_club(user=user, name="Last Slot Club")

    with pytest.raises(SubmissionLimitExceeded):
        Tip.objects.create(user=user, resource=resource, availability_signal="empty")
    assert Tip.objects.filter(user=user).count() == 24


@pytest.mark.django_db
def test_tip_defaults_to_availability_type_and_active_status():
    tip = Tip.objects.create(user=_user(), resource=_resource(), availability_signal="empty")

    assert tip.tip_type == Tip.TipType.AVAILABILITY
    assert tip.status == Tip.Status.ACTIVE
    assert tip.expires_at is None


@pytest.mark.django_db
def test_tip_can_attach_to_a_building_only():
    tip = Tip.objects.create(
        user=_user(), building=_building(), tip_type="issue", text="door jammed"
    )

    assert tip.resource_id is None
    assert tip.building is not None


@pytest.mark.django_db
def test_tip_requires_a_resource_or_a_building_at_the_db_level():
    """The CheckConstraint, exercised via bulk_create — the one write path
    that skips Tip.save() entirely (Django never calls save() for a
    bulk_create row), so this is the only way to prove the constraint
    itself, not just save()'s own duplicate check, is what's stopping an
    invalid row."""
    with pytest.raises(IntegrityError):
        Tip.objects.bulk_create([Tip(user=_user(), tip_type="issue", text="no target at all")])


@pytest.mark.django_db
def test_tip_requires_a_resource_or_a_building_via_clean():
    tip = Tip(user=_user(), tip_type="issue", text="no target at all")
    with pytest.raises(ValidationError):
        tip.full_clean()


@pytest.mark.django_db
def test_tip_requires_a_resource_or_a_building_via_save():
    tip = Tip(user=_user(), tip_type="issue", text="no target at all")
    with pytest.raises(ValidationError):
        tip.save()


@pytest.mark.django_db
def test_availability_tip_requires_a_signal_at_the_db_level():
    with pytest.raises(IntegrityError):
        Tip.objects.bulk_create([Tip(user=_user(), resource=_resource(), tip_type="availability")])


@pytest.mark.django_db
def test_availability_tip_requires_a_signal_via_clean():
    tip = Tip(user=_user(), resource=_resource(), tip_type="availability")
    with pytest.raises(ValidationError):
        tip.full_clean()


@pytest.mark.django_db
def test_availability_tip_requires_a_signal_via_save():
    tip = Tip(user=_user(), resource=_resource(), tip_type="availability")
    with pytest.raises(ValidationError):
        tip.save()


@pytest.mark.django_db
def test_a_non_availability_tip_needs_no_signal():
    tip = Tip.objects.create(user=_user(), resource=_resource(), tip_type="recommendation")

    tip.full_clean()  # does not raise
    assert tip.availability_signal is None


# --- TipVote ---------------------------------------------------------------


@pytest.mark.django_db
def test_tipvote_unique_per_user_and_tip():
    user = _user()
    tip = Tip.objects.create(user=user, resource=_resource(), availability_signal="empty")
    TipVote.objects.create(user=user, tip=tip, kind="confirm")
    with pytest.raises(IntegrityError):
        TipVote.objects.create(user=user, tip=tip, kind="resolved")


@pytest.mark.django_db
def test_tipvote_deleting_its_tip_or_user_cascades():
    user = _user()
    tip = Tip.objects.create(user=user, resource=_resource(), availability_signal="empty")
    vote = TipVote.objects.create(user=user, tip=tip, kind="confirm")

    tip.delete()
    assert not TipVote.objects.filter(pk=vote.pk).exists()

    tip = Tip.objects.create(
        user=user, resource=_resource(name="Second"), availability_signal="empty"
    )
    vote = TipVote.objects.create(user=user, tip=tip, kind="confirm")
    user.delete()
    assert not TipVote.objects.filter(pk=vote.pk).exists()


# --- Favorite ------------------------------------------------------------


@pytest.mark.django_db
def test_favorite_unique_per_user_and_target():
    user = _user()
    Favorite.objects.create(user=user, target_type=Favorite.TargetType.RESOURCE, target_id=1)
    with pytest.raises(IntegrityError):
        Favorite.objects.create(user=user, target_type=Favorite.TargetType.RESOURCE, target_id=1)


@pytest.mark.django_db
def test_favorite_covers_all_three_target_types():
    user = _user()
    building = Building.objects.create(
        name="Atkins",
        campus_number="0004",
        latitude=Decimal("35.305808"),
        longitude=Decimal("-80.732184"),
        building_type="academic",
    )
    resource = _resource()
    favorites = [
        Favorite.objects.create(
            user=user, target_type=Favorite.TargetType.BUILDING, target_id=building.pk
        ),
        Favorite.objects.create(
            user=user, target_type=Favorite.TargetType.RESOURCE, target_id=resource.pk
        ),
        Favorite.objects.create(user=user, target_type=Favorite.TargetType.PARKING, target_id=99),
    ]
    assert Favorite.objects.filter(user=user).count() == 3
    assert all(f.user_id == user.pk for f in favorites)


@pytest.mark.django_db
def test_favorite_deleting_its_user_cascades():
    user = _user()
    favorite = Favorite.objects.create(
        user=user, target_type=Favorite.TargetType.RESOURCE, target_id=1
    )
    user.delete()
    assert not Favorite.objects.filter(pk=favorite.pk).exists()


# --- Notification ----------------------------------------------------------


@pytest.mark.django_db
def test_notification_creation_default_ordering_and_str():
    user = _user()
    older = Notification.objects.create(user=user, type="club", message="Your club was approved.")
    newer = Notification.objects.create(
        user=user,
        type="waitlist",
        message="You're off the waitlist.",
        link_url="https://example.com",
    )

    assert list(Notification.objects.filter(user=user)) == [newer, older]
    assert str(newer) == f"{user.username} — waitlist: You're off the waitlist."
    assert older.link_url == ""


@pytest.mark.django_db
def test_notification_deleting_its_user_cascades():
    user = _user()
    notification = Notification.objects.create(user=user, type="report", message="Resolved.")
    user.delete()
    assert not Notification.objects.filter(pk=notification.pk).exists()

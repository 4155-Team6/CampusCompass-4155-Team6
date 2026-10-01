"""Phase 5 Tasks 2, 4, 8 — Tip, Favorite, Notification models.

In their own file (not appended to tests.py) for the same reason test_pwa.py
and test_club_membership.py are: it merges without an end-of-file conflict.
These models have no views/forms yet (student_views.py's tip form, favourite
stars, Saved and notifications pages stay disabled placeholders until
create_tip, favorites_for and notify exist — see resources/tests.py's
"Phase 5 shells" section) — this file only covers the models themselves.
"""

from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError

from resources.models import Building, Favorite, Notification, Resource, Tip
from resources.rate_limit import SubmissionLimitExceeded


def _user(username="tipper"):
    return get_user_model().objects.create_user(username=username)


def _resource(name="Vending machine"):
    return Resource.objects.create(
        name=name,
        latitude=Decimal("35.306000"),
        longitude=Decimal("-80.733000"),
    )


# --- Tip ---------------------------------------------------------------


@pytest.mark.django_db
def test_tip_creation_and_default_ordering():
    resource = _resource()
    user = _user()
    older = Tip.objects.create(user=user, resource=resource, availability_signal="moderate")
    newer = Tip.objects.create(user=user, resource=resource, availability_signal="full")

    assert list(resource.tip_set.all()) == [newer, older]
    assert str(newer) == f"{user.username} on {resource.name}: Full — no space available"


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

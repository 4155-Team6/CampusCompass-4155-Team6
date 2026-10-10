"""Phase 5B — the backend functions the Phase 5 shells were built against:
``tips.create_tip``/``latest_signals`` (A-1, A-2) and
``favorites.toggle_favorite``/``favorite_ids``/``favorites_for`` (A-3), per
docs/pipeline/group-b/07-pwa-and-phase6-plan.md §4.2.

In its own file (not appended to tests.py) for the same reason test_pwa.py
and test_club_membership.py are: it merges without an end-of-file conflict.
View-level coverage (the tip form, the favourite star, the Saved view) lives
in resources/tests.py's "Phase 5B" section; ranking's use of latest_signals
is covered by resources/tests.py's rank_resources tests. This file covers
the functions themselves, independent of any view.
"""

from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError

from resources.favorites import favorite_ids, favorites_for, toggle_favorite
from resources.models import Building, Favorite, ParkingFacility, Resource, Tip
from resources.rate_limit import SubmissionLimitExceeded
from resources.tips import create_tip, latest_signals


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


# --- create_tip (Phase 10 overhaul) --------------------------------------


@pytest.mark.django_db
def test_create_tip_records_a_tip():
    resource = _resource()
    user = _user()
    tip = create_tip(
        user=user,
        tip_type="availability",
        resource=resource,
        availability_signal="full",
        text="Packed.",
    )
    assert tip.pk is not None
    assert tip.user == user
    assert tip.resource == resource
    assert tip.availability_signal == "full"
    assert tip.text == "Packed."
    assert tip.expires_at is not None  # default lifetime applied


@pytest.mark.django_db
def test_create_tip_strips_surrounding_whitespace_from_text_and_floor_room():
    tip = create_tip(
        user=_user(),
        tip_type="availability",
        resource=_resource(),
        availability_signal="empty",
        text="  spacious  ",
        floor_room="  3rd floor  ",
    )
    assert tip.text == "spacious"
    assert tip.floor_room == "3rd floor"


@pytest.mark.django_db
def test_create_tip_rejects_an_unknown_tip_type():
    with pytest.raises(ValidationError):
        create_tip(user=_user(), tip_type="bogus", resource=_resource())
    assert Tip.objects.count() == 0


@pytest.mark.django_db
def test_create_tip_rejects_an_unknown_signal():
    with pytest.raises(ValidationError):
        create_tip(
            user=_user(), tip_type="availability", resource=_resource(), availability_signal="bogus"
        )
    assert Tip.objects.count() == 0


@pytest.mark.django_db
def test_create_tip_rejects_a_missing_signal_for_an_availability_tip():
    with pytest.raises(ValidationError):
        create_tip(user=_user(), tip_type="availability", resource=_resource())
    assert Tip.objects.count() == 0


@pytest.mark.django_db
def test_create_tip_rejects_neither_resource_nor_building():
    with pytest.raises(ValidationError):
        create_tip(user=_user(), tip_type="issue", text="no target")
    assert Tip.objects.count() == 0


@pytest.mark.django_db
def test_create_tip_accepts_a_building_only():
    building = _building()
    tip = create_tip(user=_user(), tip_type="issue", building=building, text="door jammed")
    assert tip.resource_id is None
    assert tip.building == building


@pytest.mark.django_db
def test_create_tip_ignores_a_signal_passed_for_a_non_availability_type():
    tip = create_tip(
        user=_user(),
        tip_type="recommendation",
        resource=_resource(),
        availability_signal="full",  # ignored — recommendations don't carry a signal
    )
    assert tip.availability_signal is None


@pytest.mark.django_db
def test_create_tip_shares_the_rate_limit_with_reports_and_club_registrations():
    """Tip.save already enforces this (test_phase5_models.py covers that
    directly) — this confirms create_tip doesn't swallow it."""
    resource = _resource()
    user = _user()
    for _ in range(25):
        create_tip(
            user=user, tip_type="availability", resource=resource, availability_signal="empty"
        )
    with pytest.raises(SubmissionLimitExceeded):
        create_tip(
            user=user, tip_type="availability", resource=resource, availability_signal="empty"
        )


# --- create_tip: expiry presets --------------------------------------------


@pytest.mark.django_db
def test_create_tip_default_preset_uses_the_type_default_lifetime():
    from resources.tips import TIP_DEFAULT_LIFETIME

    tip = create_tip(user=_user(), tip_type="issue", resource=_resource(), text="jammed door")

    expected = tip.created_at + TIP_DEFAULT_LIFETIME[Tip.TipType.ISSUE]
    assert abs((tip.expires_at - expected).total_seconds()) < 2


@pytest.mark.django_db
def test_create_tip_never_preset_means_no_expiry_even_for_a_type_with_a_default():
    tip = create_tip(user=_user(), tip_type="heads_up", resource=_resource(), expiry_preset="never")
    assert tip.expires_at is None


@pytest.mark.django_db
def test_create_tip_recommendation_has_no_expiry_by_default():
    tip = create_tip(user=_user(), tip_type="recommendation", resource=_resource())
    assert tip.expires_at is None


@pytest.mark.django_db
def test_create_tip_rejects_an_unknown_expiry_preset():
    with pytest.raises(ValidationError):
        create_tip(user=_user(), tip_type="issue", resource=_resource(), expiry_preset="bogus")
    assert Tip.objects.count() == 0


# --- latest_signals ------------------------------------------------------


@pytest.mark.django_db
def test_latest_signals_is_one_query_covering_several_resources():
    user = _user()
    empty_resource = _resource("Empty room")
    full_resource = _resource("Full room")
    untouched = _resource("No tips room")
    create_tip(
        user=user, tip_type="availability", resource=empty_resource, availability_signal="empty"
    )
    create_tip(
        user=user, tip_type="availability", resource=full_resource, availability_signal="full"
    )

    signals = latest_signals([empty_resource.pk, full_resource.pk, untouched.pk])

    assert signals[empty_resource.pk][0] == "empty"
    assert signals[full_resource.pk][0] == "full"
    assert untouched.pk not in signals


@pytest.mark.django_db
def test_latest_signals_keeps_only_the_newest_tip_per_resource():
    user = _user()
    resource = _resource()
    create_tip(
        user=user, tip_type="availability", resource=resource, availability_signal="moderate"
    )
    create_tip(user=user, tip_type="availability", resource=resource, availability_signal="full")

    signal, _reported_at = latest_signals([resource.pk])[resource.pk]

    assert signal == "full"


@pytest.mark.django_db
def test_latest_signals_excludes_an_expired_tip():
    import datetime

    from django.utils import timezone

    user = _user()
    resource = _resource()
    tip = create_tip(
        user=user, tip_type="availability", resource=resource, availability_signal="full"
    )
    Tip.objects.filter(pk=tip.pk).update(expires_at=timezone.now() - datetime.timedelta(hours=1))

    signals = latest_signals([resource.pk])

    assert resource.pk not in signals


@pytest.mark.django_db
def test_latest_signals_excludes_a_resolved_tip():
    user = _user()
    resource = _resource()
    tip = create_tip(
        user=user, tip_type="availability", resource=resource, availability_signal="full"
    )
    Tip.objects.filter(pk=tip.pk).update(status=Tip.Status.RESOLVED)

    signals = latest_signals([resource.pk])

    assert resource.pk not in signals


@pytest.mark.django_db
def test_latest_signals_ignores_non_availability_tip_types():
    user = _user()
    resource = _resource()
    create_tip(user=user, tip_type="issue", resource=resource, text="broken")

    signals = latest_signals([resource.pk])

    assert resource.pk not in signals


@pytest.mark.django_db
def test_latest_signals_never_includes_a_building_only_tip():
    """A building-attached availability tip has no resource_id, so it
    can never appear in a resource-keyed result — no special-casing
    needed, it's simply absent (resources/ranking.py's "buildings never
    rank" stays true without extra code)."""
    user = _user()
    resource = _resource()
    building = _building()
    create_tip(user=user, tip_type="availability", building=building, availability_signal="full")

    signals = latest_signals([resource.pk])

    assert signals == {}


# --- toggle_favorite -------------------------------------------------------


@pytest.mark.django_db
def test_toggle_favorite_creates_then_removes():
    user = _user()
    resource = _resource()

    assert toggle_favorite(user, Favorite.TargetType.RESOURCE, resource.pk) is True
    assert Favorite.objects.filter(
        user=user, target_type=Favorite.TargetType.RESOURCE, target_id=resource.pk
    ).exists()

    assert toggle_favorite(user, Favorite.TargetType.RESOURCE, resource.pk) is False
    assert not Favorite.objects.filter(user=user).exists()


@pytest.mark.django_db
def test_toggle_favorite_works_for_parking_at_the_function_level():
    """A-3's own accept criterion: parking favouriting works here even
    though no view exposes it yet (plan Q12 hold is a UI decision)."""
    user = _user()
    parking = ParkingFacility.objects.create(
        name="Deck",
        facility_type=ParkingFacility.FacilityType.DECK,
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
    )
    assert toggle_favorite(user, Favorite.TargetType.PARKING, parking.pk) is True


@pytest.mark.django_db
def test_toggle_favorite_rejects_an_unknown_target_type():
    with pytest.raises(ValidationError):
        toggle_favorite(_user(), "bogus", 1)


@pytest.mark.django_db
def test_toggle_favorite_rejects_a_target_that_does_not_exist():
    with pytest.raises(ValidationError):
        toggle_favorite(_user(), Favorite.TargetType.RESOURCE, 99999)
    assert Favorite.objects.count() == 0


# --- favorite_ids / favorites_for ------------------------------------------


@pytest.mark.django_db
def test_favorite_ids_groups_by_target_type_for_every_user():
    user = _user()
    building = _building()
    resource = _resource()
    Favorite.objects.create(
        user=user, target_type=Favorite.TargetType.BUILDING, target_id=building.pk
    )
    Favorite.objects.create(
        user=user, target_type=Favorite.TargetType.RESOURCE, target_id=resource.pk
    )

    ids = favorite_ids(user)

    assert ids[Favorite.TargetType.BUILDING] == {building.pk}
    assert ids[Favorite.TargetType.RESOURCE] == {resource.pk}
    assert ids[Favorite.TargetType.PARKING] == set()


@pytest.mark.django_db
def test_favorite_ids_is_empty_for_a_user_with_no_favorites():
    ids = favorite_ids(_user())
    assert all(value == set() for value in ids.values())


@pytest.mark.django_db
def test_favorites_for_resolves_to_real_objects_newest_first():
    user = _user()
    older = _building("Older pick")
    newer = _building("Newer pick")
    Favorite.objects.create(user=user, target_type=Favorite.TargetType.BUILDING, target_id=older.pk)
    Favorite.objects.create(user=user, target_type=Favorite.TargetType.BUILDING, target_id=newer.pk)

    favorites = favorites_for(user)

    assert favorites[Favorite.TargetType.BUILDING] == [newer, older]
    assert favorites[Favorite.TargetType.RESOURCE] == []


@pytest.mark.django_db
def test_favorites_for_leaves_out_a_favorite_whose_target_was_deleted():
    user = _user()
    resource = _resource()
    resource_id = resource.pk
    Favorite.objects.create(
        user=user, target_type=Favorite.TargetType.RESOURCE, target_id=resource_id
    )
    resource.delete()

    favorites = favorites_for(user)

    assert favorites[Favorite.TargetType.RESOURCE] == []
    # The Favorite row itself is untouched — just never surfaced.
    assert Favorite.objects.filter(user=user, target_id=resource_id).exists()

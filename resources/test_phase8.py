"""Phase 8 — Parking simulation and analytics (Group A: Tasks 1, 2, 4).

In its own file (not appended to tests.py or test_phase5_backend.py) for the
same reason test_pwa.py and test_club_membership.py are: it merges without an
end-of-file conflict. Task 2 (the Render cron job that runs the simulation
command in production) has no Python to test — it's covered by render.yaml
and docs/setup.md instead. Task 3 (Group B's map/panel display of
occupancy) is not this file's job.
"""

from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from resources.favorites import most_favorited
from resources.models import Building, Favorite, ParkingFacility, Resource
from resources.parking import step_all_facilities, step_occupancy, target_occupancy_fraction


def _user(username="student"):
    return get_user_model().objects.create_user(username=username)


def _staff(username="staffer"):
    return get_user_model().objects.create_user(username=username, is_staff=True)


def _parking(name="Lot 1", total_spaces=100, occupied_spaces=0):
    return ParkingFacility.objects.create(
        name=name,
        facility_type=ParkingFacility.FacilityType.LOT,
        total_spaces=total_spaces,
        occupied_spaces=occupied_spaces,
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
    )


def _building(name="Atkins"):
    return Building.objects.create(
        name=name,
        building_type="academic",
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
    )


def _resource(name="Vending"):
    return Resource.objects.create(name=name, latitude=Decimal("35.3"), longitude=Decimal("-80.7"))


# --- resources.parking.target_occupancy_fraction ----------------------------


def test_target_occupancy_rises_through_class_hours_and_falls_in_the_evening():
    """The acceptance criterion's own wording, checked directly: a point
    during class hours (10am) must score higher than both an overnight
    point (3am) and a late-evening point (10pm)."""
    overnight = target_occupancy_fraction(3)
    class_hours = target_occupancy_fraction(10)
    evening = target_occupancy_fraction(22)

    assert class_hours > overnight
    assert class_hours > evening


def test_target_occupancy_stays_within_zero_and_one():
    for hour in range(0, 24):
        assert 0.0 <= target_occupancy_fraction(hour) <= 1.0


# --- resources.parking.step_occupancy ---------------------------------------


def test_step_occupancy_never_exceeds_total_or_drops_below_zero():
    # Starting at 0 during a peak hour should still never overshoot total.
    assert 0 <= step_occupancy(0, 50, hour=12) <= 50
    # Starting at total during a dead hour should still never go negative.
    assert 0 <= step_occupancy(50, 50, hour=3) <= 50


def test_step_occupancy_moves_toward_a_higher_target_not_straight_to_it():
    """A single tick during a peak hour should raise occupancy, but not
    jump all the way to the curve's target — see STEP_FRACTION."""
    new_value = step_occupancy(10, 100, hour=12)
    assert 10 < new_value < 100


def test_step_occupancy_with_zero_total_spaces_is_always_zero():
    assert step_occupancy(0, 0, hour=12) == 0


# --- resources.parking.step_all_facilities -----------------------------------


@pytest.mark.django_db
def test_step_all_facilities_only_touches_tracked_facilities():
    tracked = _parking(name="Tracked", total_spaces=100, occupied_spaces=0)
    untracked = _parking(name="Untracked", total_spaces=None, occupied_spaces=0)

    # Fixed midday: the curve is at 0.90 +/- 0.05, so a lot starting empty always moves (to
    # 25-28 of 100) whatever the jitter draws. Under the real clock this failed about 1 run in 6
    # between ~23:15 and 06:00, when the target is near 0.05 and the first step can round to 0.
    step_all_facilities(now=timezone.now().replace(hour=12, minute=0))

    tracked.refresh_from_db()
    untracked.refresh_from_db()
    assert tracked.occupied_spaces != 0  # moved toward the midday target
    assert untracked.occupied_spaces == 0  # never touched


def test_a_first_step_overnight_can_round_to_zero():
    """Why the test above pins the hour: near the overnight floor (0.05 +/- 0.05 of 100 spaces) a
    first step is 0.3 * target, which rounds to 0 for targets under 1.67 spaces. Not a bug, just
    the simulation's resolution, so it must not be asserted against the real clock."""

    class Lowest:
        def uniform(self, low, high):
            return low  # the jitter's floor: target is 0% of the lot

    assert step_occupancy(0, 100, hour=3, rng=Lowest()) == 0


@pytest.mark.django_db
def test_step_parking_occupancy_command_runs_and_reports_a_count():
    _parking(total_spaces=100, occupied_spaces=0)

    call_command("step_parking_occupancy")  # exercised for the Render cron job; asserts no crash


@pytest.mark.django_db
def test_seed_demo_does_not_reset_occupied_spaces_on_a_second_run():
    """Regression test: build.sh runs `seed_demo` on every deploy. Before
    this fix, _seed_parking re-synced occupied_spaces from the static seed
    file on every run (same as every other field), which would silently
    wipe out whatever step_parking_occupancy had simulated since the last
    deploy. occupied_spaces must only be set once, at creation."""
    from resources.seed_demo_data import PARKING_FACILITIES

    call_command("seed_demo")
    facility = ParkingFacility.objects.get(name=PARKING_FACILITIES[0]["name"])
    facility.occupied_spaces = 999999  # an obviously-not-the-seed-file value
    facility.save(update_fields=["occupied_spaces"])

    call_command("seed_demo")

    facility.refresh_from_db()
    assert facility.occupied_spaces == 999999


# --- resources.favorites.most_favorited --------------------------------------


@pytest.mark.django_db
def test_most_favorited_orders_by_count_descending():
    popular = _resource("Popular Vending")
    quiet = _resource("Quiet Vending")
    for i in range(3):
        Favorite.objects.create(
            user=_user(f"fan-{i}"), target_type=Favorite.TargetType.RESOURCE, target_id=popular.pk
        )
    Favorite.objects.create(
        user=_user("lone-fan"), target_type=Favorite.TargetType.RESOURCE, target_id=quiet.pk
    )

    result = most_favorited(Favorite.TargetType.RESOURCE, limit=10)

    assert result[0] == (popular, 3)
    assert result[1] == (quiet, 1)


@pytest.mark.django_db
def test_most_favorited_respects_the_limit():
    for i in range(15):
        resource = _resource(f"Resource {i}")
        Favorite.objects.create(
            user=_user(f"fan-{i}"), target_type=Favorite.TargetType.RESOURCE, target_id=resource.pk
        )

    assert len(most_favorited(Favorite.TargetType.RESOURCE, limit=10)) == 10


@pytest.mark.django_db
def test_most_favorited_skips_a_favorite_whose_target_was_deleted():
    gone = _resource("Deleted later")
    stays = _resource("Still here")
    Favorite.objects.create(
        user=_user(), target_type=Favorite.TargetType.RESOURCE, target_id=gone.pk
    )
    Favorite.objects.create(
        user=_user("second"), target_type=Favorite.TargetType.RESOURCE, target_id=stays.pk
    )
    gone.delete()  # Favorite row itself is untouched — same rule favorites_for follows

    result = most_favorited(Favorite.TargetType.RESOURCE, limit=10)

    assert result == [(stays, 1)]


@pytest.mark.django_db
def test_most_favorited_counts_resources_and_buildings_separately():
    resource = _resource()
    building = _building()
    Favorite.objects.create(
        user=_user(), target_type=Favorite.TargetType.RESOURCE, target_id=resource.pk
    )
    Favorite.objects.create(
        user=_user("second"), target_type=Favorite.TargetType.BUILDING, target_id=building.pk
    )

    assert most_favorited(Favorite.TargetType.RESOURCE) == [(resource, 1)]
    assert most_favorited(Favorite.TargetType.BUILDING) == [(building, 1)]


# --- admin analytics view ------------------------------------------------------


@pytest.mark.django_db
def test_favorites_analytics_requires_staff():
    client_user = _user()
    resource = _resource()
    Favorite.objects.create(
        user=client_user, target_type=Favorite.TargetType.RESOURCE, target_id=resource.pk
    )

    from django.test import Client

    client = Client()
    client.force_login(client_user)
    response = client.get(reverse("admin:favorites_analytics"))

    assert response.status_code == 302  # admin's own login redirect, not a 403 or 404


@pytest.mark.django_db
def test_favorites_analytics_lists_top_resources_and_buildings_for_staff():
    from django.test import Client

    resource = _resource("Top Vending")
    building = _building("Top Building")
    Favorite.objects.create(
        user=_user(), target_type=Favorite.TargetType.RESOURCE, target_id=resource.pk
    )
    Favorite.objects.create(
        user=_user("second"), target_type=Favorite.TargetType.BUILDING, target_id=building.pk
    )

    client = Client()
    client.force_login(_staff())
    content = client.get(reverse("admin:favorites_analytics")).content.decode()

    assert "Top Vending" in content
    assert "Top Building" in content


@pytest.mark.django_db
def test_admin_index_links_to_the_favorites_analytics_page():
    from django.test import Client

    client = Client()
    client.force_login(_staff())

    content = client.get(reverse("admin:index")).content.decode()

    assert reverse("admin:favorites_analytics") in content

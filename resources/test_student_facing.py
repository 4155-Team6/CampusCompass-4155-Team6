"""Student login, ParkingFacility map pins, and the report-incorrect-info form.

Covers the three board items that were only half-built: #20 (auth page +
usable seeded passwords), #17 (parking pins in the map payload), and #6
(student-facing report form that feeds the existing admin queue).
"""

from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.urls import reverse

from resources.models import Building, ParkingFacility, Report, Resource
from resources.rate_limit import SUBMISSION_CAP
from resources.seed_demo_data import TEST_ACCOUNT_PASSWORD
from resources.tests import _map_payload_from


def _login_url_for(path):
    return f"{reverse('login')}?next={path}"


@pytest.mark.django_db
def test_login_page_loads(client):
    response = client.get(reverse("login"))
    assert response.status_code == 200
    assert b"Sign in" in response.content
    assert b"username" in response.content.lower()
    assert b"password" in response.content.lower()


@pytest.mark.django_db
def test_seeded_test_accounts_can_sign_in_with_documented_password(client):
    """seed_demo used to call set_unusable_password, so /accounts/login/
    could never succeed for test-0001 even after a login page existed."""
    call_command("seed_demo")
    user = get_user_model().objects.get(username="test-0001")
    assert user.check_password(TEST_ACCOUNT_PASSWORD)

    response = client.post(
        reverse("login"),
        {"username": "test-0001", "password": TEST_ACCOUNT_PASSWORD},
    )
    assert response.status_code == 302
    assert response.url == reverse("map")


@pytest.mark.django_db
def test_seed_demo_resets_unusable_passwords_on_re_run(client):
    """Accounts seeded before login existed must become usable after a
    later seed_demo run, not stay stuck with an unusable password."""
    call_command("seed_demo")
    user = get_user_model().objects.get(username="test-0002")
    user.set_unusable_password()
    user.save()
    assert not user.has_usable_password()

    call_command("seed_demo")
    user.refresh_from_db()
    assert user.check_password(TEST_ACCOUNT_PASSWORD)


@pytest.mark.django_db
def test_wrong_password_stays_on_the_login_page(client):
    get_user_model().objects.create_user(username="test-0001", password="CampusCompass9!")
    response = client.post(
        reverse("login"),
        {"username": "test-0001", "password": "not-the-password"},
    )
    assert response.status_code == 200
    assert b"Please enter a correct" in response.content


@pytest.mark.django_db
def test_logout_is_a_post_and_returns_to_landing(client):
    user = get_user_model().objects.create_user(username="test-0001", password="CampusCompass9!")
    client.force_login(user)
    assert client.get(reverse("logout")).status_code == 405
    response = client.post(reverse("logout"))
    assert response.status_code == 302
    assert response.url == reverse("landing")


@pytest.mark.django_db
def test_anonymous_club_register_redirects_to_login(client):
    """Now that a login page exists, bounce anonymous visitors there with
    next= so they return to the form after signing in — not the landing page."""
    response = client.get(reverse("club_register"))
    assert response.status_code == 302
    assert response.url == _login_url_for(reverse("club_register"))


@pytest.mark.django_db
def test_anonymous_club_join_redirects_to_login(client):
    from resources.clubs import approve_club, register_club

    founder = get_user_model().objects.create_user(username="founder")
    club = register_club(user=founder, name="Robotics")
    approve_club(club, approved_by=founder)

    response = client.post(reverse("club_join", args=[club.pk]))
    assert response.status_code == 302
    assert response.url.startswith(reverse("login"))
    assert not club.memberships.filter(status="requested").exists()


@pytest.mark.django_db
def test_map_payload_includes_parking_facility_pins(client):
    """Parking Amenity is a resource category. Decks and lots are
    ParkingFacility rows and must be their own pins, not that icon."""
    tracked = ParkingFacility.objects.create(
        name="Union Deck",
        facility_type=ParkingFacility.FacilityType.DECK,
        permit_type="commuter_fs",
        total_spaces=1012,
        occupied_spaces=600,
        latitude=Decimal("35.309172"),
        longitude=Decimal("-80.735175"),
    )
    untracked = ParkingFacility.objects.create(
        name="Mystery Lot",
        facility_type=ParkingFacility.FacilityType.LOT,
        latitude=Decimal("35.310000"),
        longitude=Decimal("-80.736000"),
    )

    payload = _map_payload_from(client.get(reverse("map")))
    by_name = {row["name"]: row for row in payload["parking"]}

    assert by_name["Union Deck"]["id"] == tracked.id
    assert by_name["Union Deck"]["facility_type"] == "deck"
    assert by_name["Union Deck"]["permit_type"] == "commuter_fs"
    assert by_name["Union Deck"]["total_spaces"] == 1012
    assert by_name["Union Deck"]["occupied_spaces"] == 600
    assert by_name["Union Deck"]["lat"] == pytest.approx(35.309172)
    assert by_name["Union Deck"]["lng"] == pytest.approx(-80.735175)
    assert by_name["Mystery Lot"]["id"] == untracked.id
    assert by_name["Mystery Lot"]["total_spaces"] is None
    assert payload["report_new_url"] == reverse("report_new")


@pytest.mark.django_db
def test_map_payload_parking_key_is_present_when_empty(client):
    payload = _map_payload_from(client.get(reverse("map")))
    assert payload["parking"] == []


@pytest.mark.django_db
def test_map_search_placeholder_mentions_parking(client):
    response = client.get(reverse("map"))
    assert b"Search buildings, places, parking" in response.content


@pytest.mark.django_db
def test_anonymous_report_form_redirects_to_login(client):
    response = client.get(reverse("report_new"))
    assert response.status_code == 302
    assert response.url == _login_url_for(reverse("report_new"))


@pytest.mark.django_db
def test_signed_in_student_can_submit_a_building_report(client):
    user = get_user_model().objects.create_user(username="test-0001", password="CampusCompass9!")
    building = Building.objects.create(
        name="Atkins",
        campus_number="0004",
        latitude=Decimal("35.305808"),
        longitude=Decimal("-80.732184"),
    )
    client.force_login(user)

    get_response = client.get(
        reverse("report_new"),
        {"target_type": "building", "target_id": building.pk},
    )
    assert get_response.status_code == 200
    assert b"Atkins" in get_response.content

    response = client.post(
        reverse("report_new"),
        {
            "target": f"building:{building.pk}",
            "issue_type": "closed_or_broken",
            "title": "Door stuck",
            "description": "The hours listed for Atkins are a day behind.",
        },
    )
    assert response.status_code == 302
    report = Report.objects.get()
    assert report.user == user
    assert report.target_type == Report.TargetType.BUILDING
    assert report.target_id == building.pk
    assert report.status == Report.Status.OPEN
    assert "hours listed" in report.description


@pytest.mark.django_db
def test_report_form_accepts_resource_and_parking_targets(client):
    user = get_user_model().objects.create_user(username="reporter")
    resource = Resource.objects.create(
        name="Lobby seating",
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
    )
    parking = ParkingFacility.objects.create(
        name="East Deck 1",
        facility_type=ParkingFacility.FacilityType.DECK,
        latitude=Decimal("35.304769"),
        longitude=Decimal("-80.727515"),
    )
    client.force_login(user)

    first = client.post(
        reverse("report_new"),
        {
            "target": f"resource:{resource.pk}",
            "issue_type": "closed_or_broken",
            "title": "Door stuck",
            "description": "This lounge is closed on weekends.",
        },
    )
    second = client.post(
        reverse("report_new"),
        {
            "target": f"parking:{parking.pk}",
            "issue_type": "closed_or_broken",
            "title": "Door stuck",
            "description": "Visitor rates on this deck are stale.",
        },
    )
    assert first.status_code == 302
    assert second.status_code == 302
    assert Report.objects.filter(target_type="resource", target_id=resource.pk).count() == 1
    assert Report.objects.filter(target_type="parking", target_id=parking.pk).count() == 1


@pytest.mark.django_db
def test_report_form_rejects_a_missing_target(client):
    user = get_user_model().objects.create_user(username="reporter")
    client.force_login(user)
    response = client.post(
        reverse("report_new"),
        {
            "target": "building:999999",
            "issue_type": "closed_or_broken",
            "title": "Door stuck",
            "description": "This building is not in the database.",
        },
    )
    assert response.status_code == 200
    assert not Report.objects.exists()


@pytest.mark.django_db
def test_report_form_surfaces_the_submission_cap(client):
    user = get_user_model().objects.create_user(username="reporter")
    building = Building.objects.create(
        name="Atkins",
        latitude=Decimal("35.305808"),
        longitude=Decimal("-80.732184"),
    )
    for i in range(SUBMISSION_CAP):
        Report.objects.create(
            user=user,
            target_type=Report.TargetType.BUILDING,
            target_id=building.pk,
            description=f"earlier report {i}",
        )
    client.force_login(user)
    response = client.post(
        reverse("report_new"),
        {
            "target": f"building:{building.pk}",
            "issue_type": "closed_or_broken",
            "title": "Door stuck",
            "description": "One more report that should be blocked by the cap.",
        },
    )
    assert response.status_code == 200
    assert b"Submission limit" in response.content
    assert Report.objects.filter(user=user).count() == SUBMISSION_CAP

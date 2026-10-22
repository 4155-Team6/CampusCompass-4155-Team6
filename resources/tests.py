# Create your tests here.
"""Smoke tests proving the test harness, database and core models work, plus
Phase 2 Task 9 admin registration and click-on-a-map widget coverage.
"""

import datetime
import importlib
import io
import math
import time
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.apps import apps as django_apps
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import CommandError, call_command
from django.db import IntegrityError, transaction
from django.test.utils import override_settings
from django.urls import reverse
from django.utils import timezone

from resources import ranking
from resources.clubs import register_club
from resources.models import (
    Building,
    Category,
    Club,
    ClubMembership,
    Favorite,
    Notification,
    ParkingFacility,
    Report,
    Resource,
    StudentProfile,
    Tip,
)

# The Django admin's own change_form template and our LatLngMapWidget both use
# {% static %}; whitenoise's manifest storage (the real STORAGES setting)
# needs a collectstatic manifest that does not exist in the test environment,
# so admin-rendering tests override it the same way test_landing_page_loads
# already does for the same reason.
_PLAIN_STATIC_STORAGE = override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
)


@pytest.mark.django_db
@override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
)
def test_landing_page_loads(client):
    """The placeholder landing page responds."""
    response = client.get("/")
    assert response.status_code == 200


@pytest.mark.django_db
def test_resource_can_have_multiple_categories():
    """Resource.categories is many-to-many, as the plan requires."""
    rest = Category.objects.create(name="Rest")
    quiet = Category.objects.create(name="Quiet study")
    lounge = Resource.objects.create(
        name="2nd floor lounge",
        latitude="35.307000",
        longitude="-80.735000",
    )
    lounge.categories.add(rest, quiet)

    assert lounge.categories.count() == 2
    assert rest.resources.first() == lounge


@pytest.mark.django_db
def test_resource_building_is_nullable():
    """A resource with no building is a valid standalone pin, not an error.

    The plan flags this as the Phase 2 constraint that must not be inverted:
    outdoor benches and standalone lots keep their own coordinates rather than
    being forced under a fake parent building.
    """
    resource = Resource.objects.create(
        name="Outdoor bench by the union",
        latitude="35.307000",
        longitude="-80.735000",
    )

    assert resource.building is None
    assert Resource._meta.get_field("building").null is True
    assert Resource._meta.get_field("building").blank is True


@pytest.mark.django_db
def test_category_name_is_case_insensitively_unique():
    """'Food' and 'food' cannot both exist."""
    Category.objects.create(name="Food")
    with pytest.raises(IntegrityError):
        Category.objects.create(name="food")


# --- Report model -----------------------------------------------------


@pytest.mark.django_db
def test_report_defaults_to_open_and_keeps_its_target():
    """Reports retain their target information for the shared admin queue."""
    user = get_user_model().objects.create_user(username="reporter")

    report = Report.objects.create(
        user=user,
        target_type=Report.TargetType.BUILDING,
        target_id=42,
        description="The building hours are out of date.",
    )

    assert report.status == Report.Status.OPEN
    assert report.target_type == Report.TargetType.BUILDING
    assert report.target_id == 42
    assert report.created_at is not None


@pytest.mark.django_db
def test_report_can_record_who_resolved_it():
    """A resolver is optional until a report is actioned by an administrator."""
    user_model = get_user_model()
    reporter = user_model.objects.create_user(username="reporter")
    resolver = user_model.objects.create_user(username="resolver")
    report = Report.objects.create(
        user=reporter,
        target_type=Report.TargetType.PARKING,
        target_id=7,
        description="This parking lot is no longer visitor parking.",
        status=Report.Status.RESOLVED,
        resolved_by=resolver,
    )

    assert report.resolved_by == resolver
    assert report.status == Report.Status.RESOLVED


@pytest.mark.django_db
def test_report_survives_resolver_deletion_but_clears_resolved_by():
    """Deleting the resolving admin's account must not delete the report or
    change its status -- only resolved_by should clear, per SET_NULL."""
    user_model = get_user_model()
    reporter = user_model.objects.create_user(username="reporter")
    resolver = user_model.objects.create_user(username="resolver")
    report = Report.objects.create(
        user=reporter,
        target_type=Report.TargetType.BUILDING,
        target_id=1,
        description="Wrong hours listed.",
        status=Report.Status.RESOLVED,
        resolved_by=resolver,
    )
    report_id = report.id

    resolver.delete()

    # Refetch from the database rather than trusting the in-memory instance.
    from_db = Report.objects.get(pk=report_id)
    assert from_db.resolved_by_id is None
    assert from_db.status == Report.Status.RESOLVED


@pytest.mark.django_db
def test_report_survives_submitter_deletion_but_clears_user():
    """FINDING-1: deleting a student must not take their reports with them.

    Open campus-info corrections stay in the queue with the reporter cleared
    (SET_NULL), matching resolved_by and the plan's rule that reports are
    never silently discarded.
    """
    reporter = get_user_model().objects.create_user(username="reporter")
    report = Report.objects.create(
        user=reporter,
        target_type=Report.TargetType.PARKING,
        target_id=5,
        description="This lot is always full by 9am.",
    )
    report_id = report.id

    reporter.delete()

    from_db = Report.objects.get(pk=report_id)
    assert from_db.user_id is None
    assert from_db.description == "This lot is always full by 9am."
    assert from_db.status == Report.Status.OPEN


@pytest.mark.django_db
def test_contradictory_reports_on_same_target_both_persist():
    """Two reports on the same target_type+target_id with different
    descriptions must both remain -- nothing merges or overwrites."""
    user_model = get_user_model()
    reporter_1 = user_model.objects.create_user(username="reporter1")
    reporter_2 = user_model.objects.create_user(username="reporter2")

    Report.objects.create(
        user=reporter_1,
        target_type=Report.TargetType.RESOURCE,
        target_id=42,
        description="This vending machine is completely empty.",
    )
    Report.objects.create(
        user=reporter_2,
        target_type=Report.TargetType.RESOURCE,
        target_id=42,
        description="This vending machine is fully stocked.",
    )

    matching = Report.objects.filter(target_type=Report.TargetType.RESOURCE, target_id=42)
    assert matching.count() == 2
    descriptions = set(matching.values_list("description", flat=True))
    assert descriptions == {
        "This vending machine is completely empty.",
        "This vending machine is fully stocked.",
    }


@pytest.mark.django_db
def test_reports_are_ordered_newest_first():
    """Meta.ordering = ['-created_at'] must actually hold across real rows."""
    user = get_user_model().objects.create_user(username="reporter")
    first = Report.objects.create(
        user=user, target_type=Report.TargetType.BUILDING, target_id=1, description="first"
    )
    second = Report.objects.create(
        user=user, target_type=Report.TargetType.BUILDING, target_id=1, description="second"
    )
    third = Report.objects.create(
        user=user, target_type=Report.TargetType.BUILDING, target_id=1, description="third"
    )

    ids_in_order = list(Report.objects.filter(user=user).values_list("id", flat=True))
    assert ids_in_order == [third.id, second.id, first.id]


@pytest.mark.django_db
def test_negative_target_id_rejected_at_database_level():
    """PositiveBigIntegerField must reject negative values with a real
    IntegrityError (a DB CHECK constraint), not only via full_clean()."""
    user = get_user_model().objects.create_user(username="reporter")
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Report.objects.create(
                user=user,
                target_type=Report.TargetType.RESOURCE,
                target_id=-1,
                description="negative id",
            )


@pytest.mark.django_db
def test_invalid_choice_saves_but_full_clean_rejects_it():
    """No DB-level CHECK restricts target_type/status to their choices
    (same pattern as ParkingFacility.facility_type) -- .save() accepts an
    invalid value, but full_clean() must still catch it."""
    user = get_user_model().objects.create_user(username="reporter")
    report = Report(
        user=user,
        target_type="weird_type",
        target_id=1,
        description="junk",
        status="weird_status",
    )
    report.save()  # does not raise -- no DB-level CHECK on choices

    with pytest.raises(ValidationError) as excinfo:
        report.full_clean()
    assert "target_type" in excinfo.value.message_dict
    assert "status" in excinfo.value.message_dict


# --- Phase 2 Task 9: admin registration + click-on-a-map widget ------------


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_admin_index_lists_all_four_models(admin_client):
    """/admin/ lists Building, Resource, Category and ParkingFacility."""
    response = admin_client.get(reverse("admin:index"))
    assert response.status_code == 200
    content = response.content.decode()
    for changelist_path in (
        "/admin/resources/building/",
        "/admin/resources/resource/",
        "/admin/resources/category/",
        "/admin/resources/parkingfacility/",
    ):
        assert changelist_path in content, f"{changelist_path} not linked from the admin app index"


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_resource_admin_add_form_renders_map_widget(admin_client):
    """The Resource add form renders the Leaflet map widget, not a bare input."""
    response = admin_client.get(reverse("admin:resources_resource_add"))
    assert response.status_code == 200
    content = response.content.decode()
    assert 'class="cc-latlng-map"' in content
    assert "leaflet" in content.lower()
    assert "map_widget.js" in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_building_admin_add_form_renders_map_widget(admin_client):
    """The Building add form renders the same Leaflet map widget."""
    response = admin_client.get(reverse("admin:resources_building_add"))
    assert response.status_code == 200
    content = response.content.decode()
    assert 'class="cc-latlng-map"' in content
    assert "leaflet" in content.lower()


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_parking_facility_admin_add_form_renders_map_widget(admin_client):
    """ParkingFacility was extended to the same map widget as Resource and
    Building (owner decision, follow-up to the initial Task 9 build) for
    consistency — all three coordinate-holding models get it."""
    response = admin_client.get(reverse("admin:resources_parkingfacility_add"))
    assert response.status_code == 200
    content = response.content.decode()
    assert 'class="cc-latlng-map"' in content
    assert "leaflet" in content.lower()


def test_map_widget_marker_is_draggable():
    """The marker must stay adjustable by drag, not just click-to-place —
    regression guard for the drag-to-adjust follow-up."""
    from django.contrib.staticfiles.finders import find

    widget_js_path = find("resources/admin/map_widget.js")
    assert widget_js_path, "static/resources/admin/map_widget.js not found"

    with open(widget_js_path) as widget_js_file:
        content = widget_js_file.read()

    assert "draggable: true" in content
    assert "dragend" in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_admin_resource_create_saves_clicked_coordinates(admin_client):
    """Submitting the Resource admin form with the widget's underlying field
    values (as a real map click would produce) saves them to the database,
    matching to 5 decimal places per the Phase 2 acceptance criterion."""
    clicked_lat = "35.30581"
    clicked_lng = "-80.73218"

    response = admin_client.post(
        reverse("admin:resources_resource_add"),
        data={
            "name": "Bench near the Student Union",
            "latitude": clicked_lat,
            "longitude": clicked_lng,
            "floor": "",
            "hours": "",
            "description": "",
            "typical_open_time": "",
            "typical_close_time": "",
            "building": "",
            "categories": [],
            "_save": "Save",
        },
    )

    if response.status_code == 200:
        # Form re-rendered rather than redirecting means validation failed;
        # surface the actual field errors instead of a bare status mismatch.
        raise AssertionError(response.context["adminform"].form.errors)
    assert response.status_code == 302
    resource = Resource.objects.get(name="Bench near the Student Union")
    assert round(float(resource.latitude), 5) == round(float(Decimal(clicked_lat)), 5)
    assert round(float(resource.longitude), 5) == round(float(Decimal(clicked_lng)), 5)


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_admin_building_create_saves_clicked_coordinates(admin_client):
    """Same round-trip as the Resource test, for Building."""
    clicked_lat = "35.30728"
    clicked_lng = "-80.73538"

    response = admin_client.post(
        reverse("admin:resources_building_add"),
        data={
            "name": "Test Hall",
            "campus_number": "999",
            "latitude": clicked_lat,
            "longitude": clicked_lng,
            "building_type": "academic",
            "hours": "",
            "typical_open_time": "",
            "typical_close_time": "",
            "description": "",
            "arcgis_objectid": "",
            "cafm_num": "",
            "last_synced_at_0": "",
            "last_synced_at_1": "",
            # Phase 13: the building page now has a required status select and
            # an access-windows inline, whose management form every real
            # admin POST carries.
            "access_schedule_status": "unknown",
            "access_windows-TOTAL_FORMS": "0",
            "access_windows-INITIAL_FORMS": "0",
            "access_windows-MIN_NUM_FORMS": "0",
            "access_windows-MAX_NUM_FORMS": "1000",
            "_save": "Save",
        },
    )

    if response.status_code == 200:
        raise AssertionError(response.context["adminform"].form.errors)
    assert response.status_code == 302
    building = Building.objects.get(name="Test Hall")
    assert round(float(building.latitude), 5) == round(float(Decimal(clicked_lat)), 5)
    assert round(float(building.longitude), 5) == round(float(Decimal(clicked_lng)), 5)


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_admin_parking_facility_create_saves_clicked_coordinates(admin_client):
    """Same round-trip as the Resource/Building tests, for ParkingFacility."""
    clicked_lat = "35.30612"
    clicked_lng = "-80.73391"

    response = admin_client.post(
        reverse("admin:resources_parkingfacility_add"),
        data={
            "name": "Test Deck",
            "facility_type": "deck",
            "permit_type": "",
            "total_spaces": "",
            "occupied_spaces": "0",
            "rate_details": "",
            "latitude": clicked_lat,
            "longitude": clicked_lng,
            "arcgis_objectid": "",
            "last_synced_at_0": "",
            "last_synced_at_1": "",
            "_save": "Save",
        },
    )

    if response.status_code == 200:
        raise AssertionError(response.context["adminform"].form.errors)
    assert response.status_code == 302
    facility = ParkingFacility.objects.get(name="Test Deck")
    assert round(float(facility.latitude), 5) == round(float(Decimal(clicked_lat)), 5)
    assert round(float(facility.longitude), 5) == round(float(Decimal(clicked_lng)), 5)


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_admin_resource_change_form_shows_existing_marker_data(admin_client):
    """Editing an existing Resource: the widget's data attributes carry the
    stored coordinates so the map opens centered on the existing pin, not
    blank."""
    resource = Resource.objects.create(
        name="Existing bench",
        latitude="35.312345",
        longitude="-80.741234",
    )
    response = admin_client.get(reverse("admin:resources_resource_change", args=[resource.pk]))
    content = response.content.decode()
    assert 'value="35.312345"' in content
    assert 'value="-80.741234"' in content


def test_parking_facility_registered_and_listed():
    """Sanity check that ParkingFacility is a real registered model, not just
    absent from the map-widget tests above."""
    from django.contrib import admin

    assert ParkingFacility in admin.site._registry


# --- StudentProfile ----------------------------------------------------


@pytest.mark.django_db
def test_student_profile_is_one_to_one_with_user():
    """A second StudentProfile for the same user must be rejected."""
    user = get_user_model().objects.create_user(username="test-0001")
    StudentProfile.objects.create(user=user, student_id="800000001")

    with pytest.raises(IntegrityError):
        with transaction.atomic():
            StudentProfile.objects.create(user=user, student_id="800000002")


@pytest.mark.django_db
def test_student_profile_student_id_is_unique():
    """Two different users cannot share a student_id."""
    User = get_user_model()
    user_a = User.objects.create_user(username="test-0001")
    user_b = User.objects.create_user(username="test-0002")
    StudentProfile.objects.create(user=user_a, student_id="800000001")

    with pytest.raises(IntegrityError):
        with transaction.atomic():
            StudentProfile.objects.create(user=user_b, student_id="800000001")


def test_student_profile_registered_in_admin():
    """StudentProfile is registered so test accounts stay visible/editable."""
    from django.contrib import admin

    assert StudentProfile in admin.site._registry


@pytest.mark.django_db
def test_seed_demo_creates_fabricated_student_ids():
    """Seeded test accounts get a StudentProfile matching UNCC's real 9-digit
    format (starting with 8), per the plan — fabricated, never real data."""
    call_command("seed_demo")

    profiles = StudentProfile.objects.filter(user__username__startswith="test-")
    assert profiles.count() == 3
    for profile in profiles:
        assert len(profile.student_id) == 9
        assert profile.student_id.isdigit()
        assert profile.student_id.startswith("8")


@pytest.mark.django_db
def test_seed_demo_is_idempotent_for_student_profiles():
    """Running the seed command twice must not create duplicate profiles."""
    call_command("seed_demo")
    first_count = StudentProfile.objects.count()

    call_command("seed_demo")
    second_count = StudentProfile.objects.count()

    assert first_count == second_count


@pytest.mark.django_db
def test_seed_demo_lists_student_union_dining_under_food():
    """The Food chip hid Popp Martin because the union only had rest spots
    in seed data. Real dining (Bojangles, Wendy's, and the rest of the
    food court) belongs on that building under Food."""
    call_command("seed_demo")
    union = Building.objects.get(name="Popp Martin Student Union")
    names = set(
        Resource.objects.filter(building=union, categories__name="Food").values_list(
            "name", flat=True
        )
    )
    assert "Bojangles" in names
    assert "Wendy's" in names
    assert "Shake Smart" in names
    assert "Starbucks (Student Union)" in names


@pytest.mark.django_db
def test_seed_demo_creates_clubs_with_correct_statuses_and_roles():
    """CLUBS in seed_demo_data.py goes through real register_club/approve_club/
    add_member, not raw ORM writes, so this also exercises those functions
    against realistic multi-member data."""
    call_command("seed_demo")

    assert Club.objects.count() == 8
    approved = set(Club.objects.filter(status=Club.Status.APPROVED).values_list("name", flat=True))
    pending = set(Club.objects.filter(status=Club.Status.PENDING).values_list("name", flat=True))
    assert approved == {
        "Charlotte Robotics Club",
        "Charlotte Hiking Society",
        "Debate & Discourse Society",
        # One-member clubs so a signed-in non-member (test-0001 isn't in
        # any of these) sees the non-member club page view.
        "Charlotte Film Society",
        "Niner Chess Collective",
        "Campus Gardening Club",
    }
    assert pending == {"Culinary Creators Club", "Sustainability Action Group"}

    robotics = Club.objects.get(name="Charlotte Robotics Club")
    roles = {
        m.user.username: m.role.title
        for m in ClubMembership.objects.filter(
            club=robotics, status=ClubMembership.Status.ACTIVE
        ).select_related("user", "role")
    }
    assert roles == {
        "test-0001": "President",
        "test-0002": "Treasurer",
        "test-0003": "Member",
    }
    assert robotics.submitted_by.username == "test-0001"

    # A pending club with only its president: add_member requires an
    # approved club, so no other members get added, matching real rules.
    culinary = Club.objects.get(name="Culinary Creators Club")
    assert ClubMembership.objects.filter(club=culinary).count() == 1

    # test-0001 isn't a member of any of the three one-member clubs, so
    # signing in as that account shows the non-member club page view.
    one_member_clubs = ["Charlotte Film Society", "Niner Chess Collective", "Campus Gardening Club"]
    for name in one_member_clubs:
        club = Club.objects.get(name=name)
        assert ClubMembership.objects.filter(club=club).count() == 1
        assert not ClubMembership.objects.filter(club=club, user__username="test-0001").exists()


@pytest.mark.django_db
def test_seed_demo_is_idempotent_for_clubs():
    """Running the seed command twice must not duplicate clubs or memberships."""
    call_command("seed_demo")
    first_clubs = Club.objects.count()
    first_memberships = ClubMembership.objects.count()

    call_command("seed_demo")

    assert Club.objects.count() == first_clubs
    assert ClubMembership.objects.count() == first_memberships


# ---------------------------------------------------------------------------
# Phase 3 (Group B): public campus map page and its embedded data payload.
# ---------------------------------------------------------------------------


def _map_payload_from(response):
    """Pull the json_script payload the map page embeds for map.js."""
    import json
    import re

    match = re.search(
        r'<script id="cc-map-data" type="application/json">(.*?)</script>',
        response.content.decode(),
        re.S,
    )
    assert match, "map page is missing its embedded data"
    return json.loads(match.group(1))


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_admin_report_queue_shows_contradictory_reports_as_separate_rows(admin_client):
    """Two conflicting reports on one resource both stay visible as their own rows."""
    user_model = get_user_model()
    reporter = user_model.objects.create_user(username="reporter")
    Report.objects.create(
        user=reporter,
        target_type=Report.TargetType.RESOURCE,
        target_id=42,
        description="This vending machine is completely empty.",
    )
    Report.objects.create(
        user=reporter,
        target_type=Report.TargetType.RESOURCE,
        target_id=42,
        description="This vending machine is fully stocked.",
    )

    response = admin_client.get(reverse("admin:resources_report_changelist"))
    assert response.status_code == 200
    content = response.content.decode()
    assert "This vending machine is completely empty." in content
    assert "This vending machine is fully stocked." in content


def _user_at_the_submission_cap(username):
    """A user with exactly SUBMISSION_CAP existing reports, so their next
    submission of any kind should be rejected."""
    from resources.rate_limit import SUBMISSION_CAP

    user = get_user_model().objects.create_user(username=username)
    for i in range(SUBMISSION_CAP):
        Report.objects.create(
            user=user, target_type=Report.TargetType.RESOURCE, target_id=1, description=f"r{i}"
        )
    return user


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_admin_report_add_rejects_a_capped_user_without_crashing(admin_client):
    """BUG-11: Report.save() raising SubmissionLimitExceeded used to escape
    ModelAdmin.save_model as an unhandled 500. clean() now catches it during
    the admin's own form validation, same as any other model error."""
    capped = _user_at_the_submission_cap("capped-report")

    response = admin_client.post(
        reverse("admin:resources_report_add"),
        {
            "user": capped.pk,
            "target_type": Report.TargetType.RESOURCE,
            "target_id": 1,
            "description": "overflow via admin",
            "status": Report.Status.OPEN,
        },
    )

    assert response.status_code == 200  # re-rendered form, not a crash
    assert b"Submission limit of 25 per 7 days reached" in response.content
    assert Report.objects.filter(user=capped).count() == 25


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_admin_tip_add_rejects_a_capped_user_without_crashing(admin_client):
    """Same fix as above, for Tip."""
    capped = _user_at_the_submission_cap("capped-tip")
    resource = Resource.objects.create(
        name="Vending machine", latitude=Decimal("35.3"), longitude=Decimal("-80.7")
    )

    response = admin_client.post(
        reverse("admin:resources_tip_add"),
        {
            "user": capped.pk,
            "resource": resource.pk,
            "text": "overflow via admin",
            "availability_signal": "empty",
        },
    )

    assert response.status_code == 200
    assert b"Submission limit of 25 per 7 days reached" in response.content
    assert not Tip.objects.filter(user=capped).exists()


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_admin_club_add_rejects_a_capped_user_without_crashing(admin_client):
    """Same fix as above, for Club."""
    capped = _user_at_the_submission_cap("capped-club")

    response = admin_client.post(
        reverse("admin:resources_club_add"),
        {
            "name": "Overflow Club",
            "status": Club.Status.PENDING,
            "submitted_by": capped.pk,
            "rejection_reason": "",
            "roles-TOTAL_FORMS": "0",
            "roles-INITIAL_FORMS": "0",
            "roles-MIN_NUM_FORMS": "0",
            "roles-MAX_NUM_FORMS": "1000",
            "memberships-TOTAL_FORMS": "0",
            "memberships-INITIAL_FORMS": "0",
            "memberships-MIN_NUM_FORMS": "0",
            "memberships-MAX_NUM_FORMS": "1000",
        },
    )

    assert response.status_code == 200
    assert b"Submission limit of 25 per 7 days reached" in response.content
    assert not Club.objects.filter(name="Overflow Club").exists()


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_map_payload_includes_buildings_resources_and_standalone(client):
    """Standalone resources (building null) are sent with building_id None,
    not dropped, and coordinates arrive as plain numbers."""
    rest = Category.objects.create(name="Rest", icon_key="armchair", rank_tier=1)
    building = Building.objects.create(
        name="Atkins",
        campus_number="0004",
        latitude=Decimal("35.305808"),
        longitude=Decimal("-80.732184"),
        building_type="academic",
    )
    inside = Resource.objects.create(
        name="Lobby seating",
        building=building,
        latitude=building.latitude,
        longitude=building.longitude,
    )
    inside.categories.add(rest)
    outside = Resource.objects.create(
        name="Belk Plaza benches",
        latitude=Decimal("35.306500"),
        longitude=Decimal("-80.733200"),
    )
    outside.categories.add(rest)

    payload = _map_payload_from(client.get(reverse("map")))

    assert payload["categories"] == [{"id": rest.id, "name": "Rest", "icon_key": "armchair"}]
    assert [b["name"] for b in payload["buildings"]] == ["Atkins"]
    assert payload["buildings"][0]["lat"] == pytest.approx(35.305808)

    by_name = {r["name"]: r for r in payload["resources"]}
    assert by_name["Lobby seating"]["building_id"] == building.id
    assert by_name["Belk Plaza benches"]["building_id"] is None
    assert by_name["Belk Plaza benches"]["category_ids"] == [rest.id]
    assert by_name["Belk Plaza benches"]["lng"] == pytest.approx(-80.7332)


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_map_page_has_hidden_empty_filter_overlay(client):
    """map.js fills and shows #cc-map-empty when a filter matches nothing."""
    content = client.get(reverse("map")).content.decode()
    assert '<div id="cc-map-empty" class="cc-map-empty" role="status" hidden></div>' in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_map_payload_escapes_script_breaking_names(client):
    """Names come from the admin (and later from students), so a name that
    tries to close the <script> tag must stay inert JSON."""
    Resource.objects.create(
        name="</script><script>alert(1)</script>",
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
    )
    response = client.get(reverse("map"))
    assert "<script>alert(1)</script>" not in response.content.decode()
    payload = _map_payload_from(response)
    assert payload["resources"][0]["name"] == "</script><script>alert(1)</script>"


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_map_payload_marks_anonymous_pins_unfavorited_and_has_no_login_url(client):
    """Signed out: every pin reads is_favorited: false (nothing to flip on
    a POST that would just redirect to sign-in anyway), and the payload
    carries a login_url for map.js's star to link to."""
    _building()
    _resource()
    ParkingFacility.objects.create(
        name="Deck",
        facility_type=ParkingFacility.FacilityType.DECK,
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
    )

    payload = _map_payload_from(client.get(reverse("map")))

    assert payload["is_authenticated"] is False
    assert payload["login_url"] == reverse("login")
    assert all(b["is_favorited"] is False for b in payload["buildings"])
    assert all(r["is_favorited"] is False for r in payload["resources"])
    assert all(p["is_favorited"] is False for p in payload["parking"])


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_map_payload_marks_the_signed_in_users_own_favorites(client):
    user = _student()
    building = _building()
    _resource()
    parking = ParkingFacility.objects.create(
        name="Deck",
        facility_type=ParkingFacility.FacilityType.DECK,
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
    )
    Favorite.objects.create(
        user=user, target_type=Favorite.TargetType.BUILDING, target_id=building.pk
    )
    Favorite.objects.create(
        user=user, target_type=Favorite.TargetType.PARKING, target_id=parking.pk
    )

    client.force_login(user)
    payload = _map_payload_from(client.get(reverse("map")))

    assert payload["is_authenticated"] is True
    assert payload["login_url"] is None
    assert payload["favorite_toggle_url"] == reverse("favorite_toggle")
    assert [b["is_favorited"] for b in payload["buildings"]] == [True]
    assert [r["is_favorited"] for r in payload["resources"]] == [False]
    assert [p["is_favorited"] for p in payload["parking"]] == [True]


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_map_payload_includes_an_upcoming_public_event_but_not_a_members_only_one_for_a_non_member(
    client,
):
    """Phase 7 task 10: events in the coming week get a pin; task 6: a
    members-only event's pin is absent entirely for a non-member, not just
    unclickable."""
    from datetime import timedelta

    from django.utils import timezone

    from resources.clubs import approve_club
    from resources.models import Event

    building = _building()
    president = get_user_model().objects.create_user(username="pres-mp")
    club = register_club(user=president, name="Map Club")
    approve_club(club, approved_by=get_user_model().objects.create_user(username="admin-mp"))
    now = timezone.now()
    public_event = Event.objects.create(
        club=club,
        created_by=president,
        title="Public Mixer",
        building=building,
        start_time=now + timedelta(days=1),
        end_time=now + timedelta(days=1, hours=1),
    )
    Event.objects.create(
        club=club,
        created_by=president,
        title="Members Only Meeting",
        building=building,
        members_only=True,
        start_time=now + timedelta(days=1),
        end_time=now + timedelta(days=1, hours=1),
    )
    # Outside the coming-week window — excluded regardless of visibility.
    Event.objects.create(
        club=club,
        created_by=president,
        title="Next Month",
        building=building,
        start_time=now + timedelta(days=30),
        end_time=now + timedelta(days=30, hours=1),
    )

    payload = _map_payload_from(client.get(reverse("map")))

    titles = {e["title"] for e in payload["events"]}
    assert titles == {"Public Mixer"}
    assert payload["events"][0]["building_id"] == building.pk
    assert payload["events"][0]["detail_url"] == reverse("event_detail", args=[public_event.pk])


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_map_page_query_count_does_not_grow_when_signed_in_with_favorites(
    client, django_assert_max_num_queries
):
    """Same fixed-query-count guarantee as the anonymous case, now that a
    signed-in visit also runs favorite_ids()."""
    user = _student()
    category = Category.objects.create(name="Food", icon_key="tools-kitchen-2")
    for i in range(20):
        resource = Resource.objects.create(
            name=f"Vending {i}", latitude=Decimal("35.3"), longitude=Decimal("-80.7")
        )
        resource.categories.add(category)
        Favorite.objects.create(
            user=user, target_type=Favorite.TargetType.RESOURCE, target_id=resource.pk
        )
    client.force_login(user)
    # +1 over the pre-Phase-7 count for the single events.visible_events_for
    # query map_payload now runs for the map's event pins (task 10), +2 for
    # the notification bell's unread-count filter (feature/notification-
    # badge) that base.html runs on every signed-in page view, map included,
    # +1 for Phase 10 task 8's single tip_summaries query (pin tip counts).
    with django_assert_max_num_queries(12):
        assert client.get(reverse("map")).status_code == 200


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_map_page_query_count_does_not_grow_with_resources(client, django_assert_max_num_queries):
    """Categories are prefetched, so the page costs a fixed number of queries."""
    category = Category.objects.create(name="Food", icon_key="tools-kitchen-2")
    for i in range(20):
        resource = Resource.objects.create(
            name=f"Vending {i}", latitude=Decimal("35.3"), longitude=Decimal("-80.7")
        )
        resource.categories.add(category)
    # +1 over the pre-Phase-7 count and +1 for Phase 10's tip_summaries —
    # see the signed-in test above.
    with django_assert_max_num_queries(9):
        assert client.get(reverse("map")).status_code == 200


# register_club_view / register_club — regression coverage for the post-merge
# tester's findings: anonymous submission bypassed the rate limiter and left
# clubs with no president forever (BUG-1/BUG-2), and a same-name race crashed
# with an unhandled IntegrityError instead of the usual friendly error
# (BUG-3). See docs/pipeline/group-b-plus-d/04-post-merge-bug-report.md.


@pytest.mark.django_db
def test_register_club_view_rejects_anonymous_get(client):
    """An anonymous visitor is sent to sign in, then back to the form."""
    response = client.get(reverse("club_register"))
    assert response.status_code == 302
    assert response.url == f"{reverse('login')}?next={reverse('club_register')}"


@pytest.mark.django_db
def test_register_club_view_rejects_anonymous_post(client):
    """An anonymous POST never reaches register_club, so it can neither
    create an unmanageable, president-less club nor bypass the rate limit."""
    response = client.post(reverse("club_register"), {"name": "Anon Club"})
    assert response.status_code == 302
    assert not Club.objects.filter(name="Anon Club").exists()


@pytest.mark.django_db
def test_register_club_view_authenticated_creates_pending_club_with_president(client):
    """The happy path: a signed-in submitter gets a pending club with an
    active rank-1 president membership, matching the Phase 6 acceptance
    criterion — previously untested, since the view had zero coverage."""
    user = get_user_model().objects.create_user(username="clubfounder")
    client.force_login(user)

    response = client.post(reverse("club_register"), {"name": "Robotics Club"})

    assert response.status_code == 302
    club = Club.objects.get(name="Robotics Club")
    assert club.status == Club.Status.PENDING
    assert club.submitted_by_id == user.id
    membership = ClubMembership.objects.get(club=club, user=user)
    assert membership.status == ClubMembership.Status.ACTIVE
    assert membership.role.rank == 1


@pytest.mark.django_db
def test_register_club_view_duplicate_name_shows_friendly_error_not_500(client):
    """A duplicate name reached through the view re-renders the form with a
    clear message, not a crash."""
    Club.objects.create(name="Chess Club")
    user = get_user_model().objects.create_user(username="latecomer")
    client.force_login(user)

    response = client.post(reverse("club_register"), {"name": "Chess Club"})

    assert response.status_code == 200
    assert b"already exists" in response.content
    assert Club.objects.filter(name="Chess Club").count() == 1


@pytest.mark.django_db(transaction=True)
def test_register_club_same_name_race_is_reported_as_duplicate_not_a_crash():
    """Simulates two requests racing the pre-save existence check: the
    database's unique constraint still blocks the second insert, and
    register_club must report it the same friendly way as a normal
    duplicate rather than let IntegrityError escape uncaught."""
    Club.objects.create(name="Race Club")
    user = get_user_model().objects.create_user(username="racer")

    with patch("resources.clubs.Club.objects.filter") as mock_filter:
        mock_filter.return_value.exists.return_value = False
        with pytest.raises(ValidationError, match="already exists"):
            register_club(user=user, name="Race Club")

    assert Club.objects.filter(name="Race Club").count() == 1


# resources/migrations/0007_rename_parking_category.py — regression coverage
# for the production bug this rename caused: seed_demo's get_or_create
# matches categories by name, so any environment where seed_demo had already
# run against the old "Parking" data before this migration existed got a
# *new* "Parking Amenity" row instead of a rename, leaving the old row
# behind as an orphaned, empty, duplicate filter chip.
_parking_rename = importlib.import_module("resources.migrations.0007_rename_parking_category")


@pytest.mark.django_db
def test_parking_category_migration_renames_in_place_when_no_duplicate():
    """The clean case: only the old name exists, so it's renamed in place
    (same row, same id), not replaced."""
    old = Category.objects.create(name="Parking", icon_key="parking", rank_tier=3)

    _parking_rename.rename_or_merge_parking_category(django_apps, None)

    old.refresh_from_db()
    assert old.name == "Parking Amenity"
    assert old.icon_key == "parking-amenity"


@pytest.mark.django_db
def test_parking_category_migration_merges_leftover_duplicate():
    """Reproduces the exact production bug: seed_demo already created a new
    "Parking Amenity" row (matching by name) before this migration ran,
    leaving the old "Parking" row behind, orphaned. The migration must fold
    it into the new row — reassigning any straggling resources — not error
    or leave a duplicate empty chip."""
    old = Category.objects.create(name="Parking", icon_key="parking", rank_tier=3)
    Category.objects.create(name="Parking Amenity", icon_key="parking-amenity", rank_tier=3)
    resource = Resource.objects.create(
        name="Leftover spot", latitude=Decimal("35.3"), longitude=Decimal("-80.7")
    )
    resource.categories.add(old)

    _parking_rename.rename_or_merge_parking_category(django_apps, None)

    assert not Category.objects.filter(name="Parking").exists()
    assert Category.objects.filter(name="Parking Amenity").count() == 1
    resource.refresh_from_db()
    assert list(resource.categories.values_list("name", flat=True)) == ["Parking Amenity"]


@pytest.mark.django_db
def test_parking_category_migration_is_a_no_op_once_applied():
    """Nothing left to fix: safe to call without erroring or duplicating."""
    Category.objects.create(name="Parking Amenity", icon_key="parking-amenity", rank_tier=3)

    _parking_rename.rename_or_merge_parking_category(django_apps, None)

    assert Category.objects.filter(name="Parking Amenity").count() == 1


# resources/ranking.py — Phase 4 Near Me ranking. The acceptance criteria in
# docs/pipeline/shared/01-plan.md (Phase 4) are each covered below.

_ORIGIN = (Decimal("35.305808"), Decimal("-80.732184"))  # Atkins


def _miles_north(miles):
    """A latitude exactly ``miles`` north of the origin (Haversine-exact)."""
    return _ORIGIN[0] + Decimal(repr(math.degrees(miles / 3958.8)))


def _resource_minutes_away(name, category, minutes, **fields):
    """A resource ``minutes`` of walking north of the origin."""
    miles = minutes / 60 * ranking.WALKING_SPEED_MPH
    resource = Resource.objects.create(
        name=name, latitude=_miles_north(miles), longitude=_ORIGIN[1], **fields
    )
    resource.categories.add(category)
    return resource


def test_ranking_score_matches_the_design_reference_worked_example():
    """Café, tier 2, 1 min, reported empty: 20 - 1.5 + 5 = 23.5.
    Lounge, tier 1, 9 min, reported empty: 30 - 13.5 + 5 = 21.5."""
    assert ranking.score(2, 1, "empty") == pytest.approx(23.5)
    assert ranking.score(1, 9, "empty") == pytest.approx(21.5)
    assert ranking.score(1, 0, "full") == pytest.approx(22)
    assert ranking.score(1, 0, None, closed=True) == pytest.approx(30 - ranking.CLOSED_PENALTY)


def test_walk_minutes_uses_two_and_a_half_mph():
    assert ranking.walk_minutes(2.5) == pytest.approx(60)
    assert ranking.walk_minutes(0) == 0


@pytest.mark.django_db
def test_nearby_tier_two_outranks_distant_tier_one():
    """A tier-2 resource one minute away beats a tier-1 resource nine away."""
    rest = Category.objects.create(name="Rest", rank_tier=1)
    food = Category.objects.create(name="Food", rank_tier=2)
    _resource_minutes_away("Lounge", rest, 9)
    _resource_minutes_away("Café", food, 1)

    ranked = ranking.rank_resources(*_ORIGIN)

    assert [r.resource.name for r in ranked] == ["Café", "Lounge"]
    assert ranked[0].walk_minutes == pytest.approx(1, abs=0.01)
    assert ranked[0].score == pytest.approx(18.5, abs=0.02)


@pytest.mark.django_db
def test_equal_distance_ranks_tier_one_first():
    rest = Category.objects.create(name="Rest", rank_tier=1)
    food = Category.objects.create(name="Food", rank_tier=2)
    _resource_minutes_away("A vending machine", food, 3)
    _resource_minutes_away("Z bench", rest, 3)

    ranked = ranking.rank_resources(*_ORIGIN)

    assert [r.resource.name for r in ranked] == ["Z bench", "A vending machine"]


@pytest.mark.django_db
def test_multi_category_resource_ranks_on_its_best_tier():
    rest = Category.objects.create(name="Rest", rank_tier=1)
    study = Category.objects.create(name="Quiet Study", rank_tier=3)
    lounge = _resource_minutes_away("Study lounge", study, 2)
    lounge.categories.add(rest)

    [result] = ranking.rank_resources(*_ORIGIN)

    assert result.tier == 1


@pytest.mark.django_db
def test_uncategorised_resource_ranks_as_lowest_tier():
    Resource.objects.create(name="Mystery spot", latitude=_ORIGIN[0], longitude=_ORIGIN[1])
    [result] = ranking.rank_resources(*_ORIGIN)
    assert result.tier == ranking.DEFAULT_TIER


@pytest.mark.django_db
def test_buildings_never_appear_in_ranking():
    Building.objects.create(
        name="Atkins", campus_number="0004", latitude=_ORIGIN[0], longitude=_ORIGIN[1]
    )
    rest = Category.objects.create(name="Rest", rank_tier=1)
    _resource_minutes_away("Lobby seating", rest, 0)

    ranked = ranking.rank_resources(*_ORIGIN)

    assert all(isinstance(r.resource, Resource) for r in ranked)
    assert [r.resource.name for r in ranked] == ["Lobby seating"]


@pytest.mark.django_db
def test_closed_resource_is_penalised_and_blank_hours_are_not():
    food = Category.objects.create(name="Food", rank_tier=2)
    _resource_minutes_away(
        "Café",
        food,
        1,
        typical_open_time=datetime.time(7),
        typical_close_time=datetime.time(15),
    )
    _resource_minutes_away("Vending machine", food, 5)  # no hours: never closed
    evening = timezone.make_aware(datetime.datetime(2026, 10, 1, 20, 0))
    morning = timezone.make_aware(datetime.datetime(2026, 10, 1, 9, 0))

    at_night = {r.resource.name: r for r in ranking.rank_resources(*_ORIGIN, now=evening)}
    in_morning = {r.resource.name: r for r in ranking.rank_resources(*_ORIGIN, now=morning)}

    assert at_night["Café"].is_closed
    assert not at_night["Vending machine"].is_closed
    assert not in_morning["Café"].is_closed
    assert in_morning["Café"].score - at_night["Café"].score == pytest.approx(
        ranking.CLOSED_PENALTY
    )
    assert [r.resource.name for r in ranking.rank_resources(*_ORIGIN, now=evening)][0] == (
        "Vending machine"
    )


@pytest.mark.django_db
def test_rank_resources_reads_the_most_recent_tip():
    """BUG-9: ranking used to be a hardcoded stub that always returned
    None, so a resource's most recent tip never affected its Near Me score.
    Tip.Meta.ordering is -created_at, so the latest tip should win even when
    an older, different-signal tip exists."""
    food = Category.objects.create(name="Food", rank_tier=2)
    cafe = _resource_minutes_away("Café", food, 1)
    user = get_user_model().objects.create_user(username="tipper")

    [result] = ranking.rank_resources(*_ORIGIN)
    assert result.availability is None

    Tip.objects.create(user=user, resource=cafe, availability_signal="full")
    [result] = ranking.rank_resources(*_ORIGIN)
    assert result.availability == "full"

    Tip.objects.create(user=user, resource=cafe, availability_signal="empty")
    [result] = ranking.rank_resources(*_ORIGIN)
    assert result.availability == "empty"


@pytest.mark.django_db
def test_rank_resources_ignores_an_expired_tip():
    """Phase 10 overhaul: a tip's own expires_at (not a fixed recent-window
    cutoff) decides how current it is — an expired tip scores neutral, the
    same as no tip at all, not just "the latest tip always counts forever"."""
    food = Category.objects.create(name="Food", rank_tier=2)
    cafe = _resource_minutes_away("Café", food, 1)
    user = get_user_model().objects.create_user(username="tipper")
    now = timezone.now()
    stale = Tip.objects.create(user=user, resource=cafe, availability_signal="full")
    Tip.objects.filter(pk=stale.pk).update(expires_at=now - datetime.timedelta(minutes=1))

    [result] = ranking.rank_resources(*_ORIGIN, now=now)

    assert result.availability is None


@pytest.mark.django_db
def test_rank_resources_ignores_a_resolved_tip():
    food = Category.objects.create(name="Food", rank_tier=2)
    cafe = _resource_minutes_away("Café", food, 1)
    user = get_user_model().objects.create_user(username="tipper")
    resolved = Tip.objects.create(user=user, resource=cafe, availability_signal="full")
    Tip.objects.filter(pk=resolved.pk).update(status=Tip.Status.RESOLVED)

    [result] = ranking.rank_resources(*_ORIGIN)

    assert result.availability is None


@pytest.mark.django_db
def test_a_resource_with_a_recent_full_tip_ranks_lower_than_one_reported_empty():
    """Plan's Phase 5 acceptance criterion, worked end to end through
    rank_resources rather than just the score() formula in isolation."""
    food = Category.objects.create(name="Food", rank_tier=2)
    full_cafe = _resource_minutes_away("Packed café", food, 1)
    empty_cafe = _resource_minutes_away("Open café", food, 1)
    user = get_user_model().objects.create_user(username="tipper")
    Tip.objects.create(user=user, resource=full_cafe, availability_signal="full")
    Tip.objects.create(user=user, resource=empty_cafe, availability_signal="empty")

    ranked = {r.resource.name: r for r in ranking.rank_resources(*_ORIGIN)}

    assert ranked["Packed café"].availability == "full"
    assert ranked["Open café"].availability == "empty"
    assert ranked["Open café"].score > ranked["Packed café"].score


def test_hours_that_run_past_midnight():
    late = Resource(typical_open_time=datetime.time(18), typical_close_time=datetime.time(2))
    assert not ranking.is_closed(late, datetime.time(23))
    assert not ranking.is_closed(late, datetime.time(1))
    assert ranking.is_closed(late, datetime.time(12))


def test_equal_open_and_close_times_mean_open_all_day():
    always = Resource(typical_open_time=datetime.time(0), typical_close_time=datetime.time(0))
    assert not ranking.is_closed(always, datetime.time(3))
    assert not ranking.is_closed(always, datetime.time(15))


def test_hours_boundaries_open_at_opening_closed_at_closing():
    cafe = Resource(typical_open_time=datetime.time(7), typical_close_time=datetime.time(15))
    assert not ranking.is_closed(cafe, datetime.time(7))
    assert ranking.is_closed(cafe, datetime.time(15))
    assert ranking.is_closed(cafe, datetime.time(6, 59))


@pytest.mark.django_db
def test_ranking_full_seed_dataset_under_one_second(django_assert_max_num_queries):
    call_command("seed_demo", stdout=io.StringIO())
    started = time.perf_counter()
    # 3 for resources, categories and tip signals, plus 2 for the building
    # access snapshot (calendar periods and access windows, Phase 13). The
    # budget does not grow with the number of buildings.
    with django_assert_max_num_queries(5):
        ranked = ranking.rank_resources(*_ORIGIN)
    assert time.perf_counter() - started < 1
    assert len(ranked) == Resource.objects.count()
    scores = [r.score for r in ranked]
    assert scores == sorted(scores, reverse=True)


@pytest.mark.django_db
def test_rank_nearby_command_prints_a_ranked_list():
    Building.objects.create(
        name="Atkins", campus_number="0004", latitude=_ORIGIN[0], longitude=_ORIGIN[1]
    )
    rest = Category.objects.create(name="Rest", rank_tier=1)
    _resource_minutes_away("Lobby seating", rest, 0)
    out = io.StringIO()

    call_command("rank_nearby", "atkins", stdout=out)

    assert "Near Me from Atkins" in out.getvalue()
    assert "Lobby seating" in out.getvalue()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "args, message",
    [
        (["Nowhere"], "No building matches"),
        (["Atkins", "--limit", "0"], "--limit must be at least 1"),
    ],
)
def test_rank_nearby_command_rejects_bad_input(args, message):
    Building.objects.create(
        name="Atkins", campus_number="0004", latitude=_ORIGIN[0], longitude=_ORIGIN[1]
    )
    with pytest.raises(CommandError, match=message):
        call_command("rank_nearby", *args)


@pytest.mark.django_db
def test_rank_nearby_command_asks_to_narrow_an_ambiguous_name():
    for name in ("Cato Hall", "Cameron Hall"):
        Building.objects.create(name=name, latitude=_ORIGIN[0], longitude=_ORIGIN[1])
    with pytest.raises(CommandError, match="matches several buildings"):
        call_command("rank_nearby", "hall")


# /api/near-me/ — Phase 4 Tasks 3-4: the map's Near Me control fetches this
# with the browser's location, or with a building when location is denied.


@pytest.mark.django_db
def test_near_me_ranks_from_a_location(client):
    rest = Category.objects.create(name="Rest", rank_tier=1)
    food = Category.objects.create(name="Food", rank_tier=2)
    _resource_minutes_away("Lounge", rest, 9)
    cafe = _resource_minutes_away("Café", food, 1)

    response = client.get(reverse("near_me"), {"lat": _ORIGIN[0], "lng": _ORIGIN[1]})

    assert response.status_code == 200
    body = response.json()
    assert body["origin"] == {"type": "location"}
    assert [r["name"] for r in body["results"]] == ["Café", "Lounge"]
    first = body["results"][0]
    assert first["id"] == cafe.id
    assert first["tier"] == 2
    assert first["walk_minutes"] == pytest.approx(1, abs=0.1)
    assert first["score"] == pytest.approx(18.5, abs=0.1)
    assert first["availability"] is None
    assert first["is_closed"] is False


@pytest.mark.django_db
def test_near_me_ranks_from_a_building_when_location_is_unavailable(client):
    atkins = Building.objects.create(
        name="Atkins", campus_number="0004", latitude=_ORIGIN[0], longitude=_ORIGIN[1]
    )
    rest = Category.objects.create(name="Rest", rank_tier=1)
    _resource_minutes_away("Lobby seating", rest, 0)

    response = client.get(reverse("near_me"), {"building": atkins.id})

    body = response.json()
    assert body["origin"] == {"type": "building", "id": atkins.id, "name": "Atkins"}
    assert [r["name"] for r in body["results"]] == ["Lobby seating"]
    assert all("campus_number" not in r for r in body["results"])  # no buildings ranked


@pytest.mark.django_db
def test_near_me_follows_the_category_filter(client):
    rest = Category.objects.create(name="Rest", rank_tier=1)
    food = Category.objects.create(name="Food", rank_tier=2)
    _resource_minutes_away("Bench", rest, 1)
    both = _resource_minutes_away("Food court seating", food, 2)
    both.categories.add(rest)
    _resource_minutes_away("Vending", food, 3)

    response = client.get(
        reverse("near_me"), {"lat": _ORIGIN[0], "lng": _ORIGIN[1], "category": [food.id]}
    )

    assert [r["name"] for r in response.json()["results"]] == ["Food court seating", "Vending"]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "params, status",
    [
        ({}, 400),
        ({"lat": "35.3"}, 400),
        ({"lat": "abc", "lng": "-80.7"}, 400),
        ({"lat": "95", "lng": "-80.7"}, 400),
        ({"lat": "nan", "lng": "-80.7"}, 400),
        ({"lat": "35.3", "lng": "-80.7", "category": "food"}, 400),
        ({"building": "999999"}, 404),
        ({"building": "abc"}, 404),
    ],
)
def test_near_me_rejects_bad_input_with_a_json_error(client, params, status):
    response = client.get(reverse("near_me"), params)
    assert response.status_code == status
    assert "error" in response.json()


@pytest.mark.django_db
def test_near_me_is_read_only(client):
    assert client.post(reverse("near_me"), {"lat": "35.3", "lng": "-80.7"}).status_code == 405
    assert client.head(reverse("near_me"), {"lat": "35.3", "lng": "-80.7"}).status_code == 200


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_map_page_points_near_me_control_at_the_endpoint(client):
    content = client.get(reverse("map")).content.decode()
    assert f'data-near-me-url="{reverse("near_me")}"' in content


# ---------------------------------------------------------------------------
# Phase 5A (Group B): nav shell, sign in / out, profile, place detail pages,
# the report-a-problem form, and clubs browse. See
# docs/pipeline/group-b/05-06-plan.md, "Phase 5A". Since the merge with main
# (docs/pipeline/group-b/08-integration-build-notes.md), sign-in, sign-out and
# the report form are Group D's views rendered with Group B's templates; these
# tests check Group B's pages and links through D's views. They create their
# own users rather than relying on the seed's shared password.
# ---------------------------------------------------------------------------

_TEST_PASSWORD = "compass-test-pw-5a"


def _student(username="test-5a", first_name="Jordan", last_name="Testuser"):
    """A user who can sign in with ``_TEST_PASSWORD``."""
    return get_user_model().objects.create_user(
        username=username,
        password=_TEST_PASSWORD,
        first_name=first_name,
        last_name=last_name,
    )


def _building(name="Atkins Library", **extra):
    return Building.objects.create(
        name=name,
        campus_number="0004",
        latitude=Decimal("35.305808"),
        longitude=Decimal("-80.732184"),
        building_type="academic",
        **extra,
    )


def _resource(name="Vending machine", building=None, **extra):
    return Resource.objects.create(
        name=name,
        building=building,
        latitude=Decimal("35.306000"),
        longitude=Decimal("-80.733000"),
        **extra,
    )


def _report_url(target_type, target_id):
    """Group D's report form with a target preselected, as Group B's pages link to it."""
    return f"{reverse('report_new')}?target_type={target_type}&target_id={target_id}"


def _report_data(target_type, target_id, description):
    """POST data for Group D's ReportForm (``target`` is ``<type>:<id>``)."""
    return {"target": f"{target_type}:{target_id}", "description": description}


def _fill_submissions(user, reports, clubs=0):
    """Give ``user`` this many reports and club registrations, all made now."""
    for i in range(reports):
        Report.objects.create(
            user=user, target_type=Report.TargetType.RESOURCE, target_id=1, description=f"r{i}"
        )
    for i in range(clubs):
        Club.objects.create(name=f"Quota club {i}", submitted_by=user)


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
@pytest.mark.parametrize("url", ["/", "/map/", "/events/", "/clubs/", "/saved/"])
def test_public_pages_load_with_all_four_nav_tabs(client, url):
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    for tab in ("/map/", "/events/", "/saved/", "/profile/"):
        assert f'href="{tab}"' in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_nav_marks_only_the_current_tab(client):
    content = client.get("/events/").content.decode()
    assert content.count('aria-current="page"') == 1
    assert 'href="/events/" aria-current="page"' in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
@pytest.mark.parametrize("signed_in", [False, True])
def test_nav_has_no_sign_in_or_sign_out_they_live_on_profile(client, signed_in):
    """Owner decision: four tabs only; signing in and out is on the Profile page."""
    if signed_in:
        client.force_login(_student())
    content = client.get("/events/").content.decode()
    nav = content[content.index('<nav class="cc-nav"') : content.index("</nav>")]
    assert "/accounts/login/" not in nav
    assert "/accounts/logout/" not in nav
    assert nav.count('class="cc-tab"') == 4


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_profile_tab_prompts_anonymous_visitors_to_sign_in_without_redirecting(client):
    response = client.get("/profile/")
    assert response.status_code == 200
    content = response.content.decode()
    assert 'href="/accounts/login/?next=/profile/"' in content
    assert "Sign out" not in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_profile_offers_a_post_sign_out_form_when_signed_in(client):
    client.force_login(_student())
    content = client.get("/profile/").content.decode()
    assert '<form method="post" action="/accounts/logout/"' in content
    assert "csrfmiddlewaretoken" in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_events_tab_shows_nothing_scheduled_when_empty(client):
    content = client.get("/events/").content.decode()
    assert "Nothing scheduled" in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_saved_tab_prompts_anonymous_visitors_to_sign_in_without_redirecting(client):
    response = client.get("/saved/")
    assert response.status_code == 200
    assert 'href="/accounts/login/?next=/saved/"' in response.content.decode()


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_saved_tab_says_nothing_saved_yet_when_signed_in(client):
    client.force_login(_student())
    content = client.get("/saved/").content.decode()
    # Phase 19f A replaced the two empty lists with one empty-state card (plan J-9).
    assert "Nothing saved yet" in content
    assert "Open Explore" in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_saved_tab_lists_favourited_buildings_and_resources(client):
    """B-5B task 5: the Saved tab reads favorites_for(user), newest first,
    with a Remove button that posts back to the same toggle route the
    detail-page star uses."""
    user = _student()
    client.force_login(user)
    building = _building()
    resource = _resource()
    Favorite.objects.create(user=user, target_type="building", target_id=building.pk)
    Favorite.objects.create(user=user, target_type="resource", target_id=resource.pk)

    content = client.get("/saved/").content.decode()

    assert building.name in content
    assert resource.name in content
    # Phase 19f A cards (plan J-9): the empty state is gone once places are saved.
    assert "Nothing saved yet" not in content
    assert content.count('action="/favorites/toggle/"') == 2


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_landing_page_links_to_map_and_clubs_without_coming_soon_copy(client):
    content = client.get("/").content.decode()
    assert 'href="/map/"' in content
    assert 'href="/clubs/"' in content
    assert "coming soon" not in content.lower()


@pytest.mark.django_db
def test_report_form_sends_anonymous_visitors_to_login(client):
    resource = _resource()
    response = client.get(_report_url("resource", resource.pk))
    assert response.status_code == 302
    assert response.url.startswith("/accounts/login/?next=/reports/new/")


@pytest.mark.django_db
@pytest.mark.parametrize(
    "next_url, expected",
    [(None, "/map/"), ("/profile/", "/profile/"), ("https://evil.example/", "/map/")],
)
def test_login_redirects_to_map_or_a_safe_next(client, next_url, expected):
    _student()
    data = {"username": "test-5a", "password": _TEST_PASSWORD}
    if next_url:
        data["next"] = next_url
    response = client.post(reverse("login"), data)
    assert response.status_code == 302
    assert response.url == expected
    assert "_auth_user_id" in client.session


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_login_with_a_wrong_password_shows_an_error_and_stays_signed_out(client):
    _student()
    response = client.post(reverse("login"), {"username": "test-5a", "password": "wrong"})
    assert response.status_code == 200
    assert "Please enter a correct username and password" in response.content.decode()
    assert "_auth_user_id" not in client.session


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_login_page_links_to_sign_up_and_has_no_reset(client):
    """Phase 19h-1: the page offers self-service sign-up; password reset
    needs email, which stays out of scope (master plan section 7)."""
    content = client.get(reverse("login")).content.decode()
    assert '<a class="cc-rd-link" href="/signup/">Create an account</a>' in content
    assert "Sign in with a test account provided by the team" not in content
    assert "password_reset" not in content
    assert "/accounts/password/" not in content


@pytest.mark.django_db
def test_logout_is_post_only_and_ends_the_session(client):
    client.force_login(_student())

    # A GET (e.g. a prefetched link) must not sign the user out.
    assert client.get(reverse("logout")).status_code == 405
    assert client.get(reverse("profile")).status_code == 200

    # Group D's LogoutView with LOGOUT_REDIRECT_URL: back to the landing page.
    response = client.post(reverse("logout"))
    assert response.status_code == 302
    assert response.url == "/"
    assert "_auth_user_id" not in client.session


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_profile_shows_account_and_submissions_this_week(client):
    user = _student()
    _fill_submissions(user, reports=3)
    client.force_login(user)
    content = client.get(reverse("profile")).content.decode()
    assert "Jordan Testuser" in content
    assert "test-5a" in content
    # Phase 19h-1 (plan J-21): "Test account" only marks seeded accounts,
    # the ones with a StudentProfile; this user has none.
    assert "Test account" not in content
    assert "Submissions this week: 3 of 25" in content
    StudentProfile.objects.create(user=user, student_id="T-5A")
    assert "Test account" in client.get(reverse("profile")).content.decode()


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_profile_submission_count_ignores_reports_older_than_a_week(client):
    user = _student()
    _fill_submissions(user, reports=2)
    Report.objects.filter(user=user).update(created_at=timezone.now() - datetime.timedelta(days=8))
    client.force_login(user)
    assert "Submissions this week: 0 of 25" in client.get(reverse("profile")).content.decode()


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_profile_lists_registered_clubs_with_their_approval_state(client):
    from resources.clubs import approve_club, reject_club

    user = _student()
    register_club(user=user, name="Pending Club")
    rejected = register_club(user=user, name="Rejected Club")
    reject_club(rejected, reason="Duplicate of the Chess Club.")
    approved = register_club(user=user, name="Approved Club")
    approve_club(approved, approved_by=None)
    client.force_login(user)

    content = client.get(reverse("profile")).content.decode()

    assert "Waiting for approval" in content
    assert "Not approved: Duplicate of the Chess Club." in content
    assert f'<a href="/clubs/{approved.pk}/">Approved Club</a>' in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_profile_my_clubs_shows_role_and_pending_requests(client):
    from resources.clubs import seed_default_roles

    user = _student()
    active_club = Club.objects.create(name="Robotics", status=Club.Status.APPROVED)
    seed_default_roles(active_club)
    ClubMembership.objects.create(
        user=user,
        club=active_club,
        role=active_club.roles.get(rank=3),
        status=ClubMembership.Status.ACTIVE,
    )
    requested_club = Club.objects.create(name="Chess", status=Club.Status.APPROVED)
    ClubMembership.objects.create(user=user, club=requested_club)
    client.force_login(user)

    content = client.get(reverse("profile")).content.decode()

    assert "Robotics" in content
    assert "Officer · Active" in content
    assert "Chess" in content
    assert "Request pending" in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_profile_links_to_browse_clubs_and_sign_out(client):
    """Register a club is club_list-only now (feature/club-page-changes)."""
    client.force_login(_student())
    content = client.get(reverse("profile")).content.decode()
    assert 'href="/clubs/register/"' not in content
    assert 'href="/clubs/"' in content
    assert content.count('action="/accounts/logout/"') == 1  # on the page, not in the nav


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_building_detail_shows_building_and_links_its_resources(client):
    building = _building(hours="M-F 7am-11pm", description="The main library.")
    inside = _resource("Quiet room", building=building, floor="3")
    content = client.get(reverse("building_detail", args=[building.pk])).content.decode()
    assert "Atkins Library" in content
    assert "Building 0004 · academic" in content
    assert "M-F 7am-11pm" in content
    assert "The main library." in content
    assert f'href="/resources/{inside.pk}/"' in content
    assert f'href="/reports/new/?target_type=building&amp;target_id={building.pk}"' in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_resource_detail_shows_categories_building_floor_and_hours(client):
    food = Category.objects.create(name="Food", icon_key="tools-kitchen-2", rank_tier=2)
    building = _building()
    resource = _resource(building=building, floor="2", hours="Always open", description="Snacks.")
    resource.categories.add(food)
    content = client.get(reverse("resource_detail", args=[resource.pk])).content.decode()
    assert "Vending machine" in content
    assert "Food" in content
    assert f'<a href="/buildings/{building.pk}/">Atkins Library</a>' in content
    assert "Floor:</strong> 2" in content
    assert "Always open" in content
    assert "Snacks." in content
    assert f'href="/reports/new/?target_type=resource&amp;target_id={resource.pk}"' in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_standalone_resource_page_says_not_inside_a_building(client):
    resource = _resource()
    content = client.get(reverse("resource_detail", args=[resource.pk])).content.decode()
    assert "Not inside a building" in content


@pytest.mark.django_db
@pytest.mark.parametrize("url_name", ["building_detail", "resource_detail"])
def test_detail_pages_404_for_an_unknown_id(client, url_name):
    assert client.get(reverse(url_name, args=[999999])).status_code == 404


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_detail_pages_never_show_structured_open_close_times_or_scores(client):
    hours = {
        "typical_open_time": datetime.time(7, 17),
        "typical_close_time": datetime.time(22, 43),
    }
    building = _building(**hours)
    resource = _resource(building=building, **hours)
    for url in (
        reverse("building_detail", args=[building.pk]),
        reverse("resource_detail", args=[resource.pk]),
    ):
        content = client.get(url).content.decode()
        for fragment in ("7:17", "07:17", "22:43", "10:43", "score", "Score"):
            assert fragment not in content, (url, fragment)


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_map_page_passes_detail_url_patterns_for_map_js(client):
    content = client.get(reverse("map")).content.decode()
    assert 'data-building-url="/buildings/0/"' in content
    assert 'data-resource-url="/resources/0/"' in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_report_form_shows_the_target_name(client):
    resource = _resource()
    client.force_login(_student())
    response = client.get(_report_url("resource", resource.pk))
    assert response.status_code == 200
    content = response.content.decode()
    # Group B's layout, rendered by Group D's view, naming the preselected target.
    assert "<h1>Report a problem</h1>" in content
    assert "About Resource — Vending machine" in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
@pytest.mark.parametrize("target_type", ["building", "resource"])
def test_report_creates_a_row_and_thanks_the_user_on_the_map(client, target_type):
    target = _building() if target_type == "building" else _resource()
    user = _student()
    client.force_login(user)

    response = client.post(
        reverse("report_new"), _report_data(target_type, target.pk, "  The hours are wrong.  ")
    )

    # Group D's view sends the student back to the map with its own message.
    assert response.status_code == 302
    assert response.url == "/map/"
    report = Report.objects.get()
    assert (report.user, report.target_type, report.target_id) == (user, target_type, target.pk)
    assert report.description == "The hours are wrong."
    assert report.status == Report.Status.OPEN
    followed = client.get(response.url).content.decode()
    assert "Thanks — your report is in the admin queue." in followed


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_report_at_the_combined_limit_is_refused_with_the_retry_date(client):
    """Phase 5: a 26th submission in 7 days is rejected with a date. The
    count spans reports and club registrations (Group D's rate limit)."""
    resource = _resource()
    user = _student()
    _fill_submissions(user, reports=20, clubs=5)
    client.force_login(user)
    before = Report.objects.count()

    response = client.post(
        reverse("report_new"), _report_data("resource", resource.pk, "It is broken today.")
    )

    assert response.status_code == 200
    assert "You can submit again on" in response.content.decode()
    assert Report.objects.count() == before


@pytest.mark.django_db
def test_report_just_under_the_limit_succeeds(client):
    resource = _resource()
    user = _student()
    _fill_submissions(user, reports=19, clubs=5)
    client.force_login(user)
    before = Report.objects.count()

    response = client.post(
        reverse("report_new"), _report_data("resource", resource.pk, "It is broken today.")
    )

    assert response.status_code == 302
    assert Report.objects.count() == before + 1


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_contradictory_reports_from_the_form_stay_separate_in_the_admin_queue(client, admin_client):
    resource = _resource()
    for username, text in (("alice", "It is completely empty."), ("bob", "It is fully stocked.")):
        client.force_login(_student(username=username))
        response = client.post(reverse("report_new"), _report_data("resource", resource.pk, text))
        assert response.status_code == 302

    assert Report.objects.filter(target_type="resource", target_id=resource.pk).count() == 2
    response = admin_client.get("/admin/resources/report/?target_type=resource")
    assert response.status_code == 200
    content = response.content.decode()
    assert "It is completely empty." in content
    assert "It is fully stocked." in content
    assert "2 reports" in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
@pytest.mark.parametrize("target", ["resource:999999", "banana:1"])
def test_report_to_an_unknown_target_shows_an_error_and_saves_nothing(client, target):
    """Group D's form refuses it with a field error (Group B's old view gave a 404)."""
    _resource()
    client.force_login(_student())
    response = client.post(
        reverse("report_new"), {"target": target, "description": "It is broken today."}
    )
    assert response.status_code == 200
    assert 'class="errorlist"' in response.content.decode()
    assert Report.objects.count() == 0


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
@pytest.mark.parametrize("description", ["", "    \n  "])
def test_blank_report_shows_a_form_error_and_saves_nothing(client, description):
    resource = _resource()
    client.force_login(_student())
    response = client.post(
        reverse("report_new"), _report_data("resource", resource.pk, description)
    )
    assert response.status_code == 200
    assert "This field is required." in response.content.decode()
    assert Report.objects.count() == 0


@pytest.mark.django_db
def test_report_without_a_csrf_token_is_forbidden():
    from django.test import Client

    resource = _resource()
    csrf_client = Client(enforce_csrf_checks=True)
    csrf_client.force_login(_student())
    response = csrf_client.post(
        reverse("report_new"), _report_data("resource", resource.pk, "It is broken today.")
    )
    assert response.status_code == 403
    assert Report.objects.count() == 0


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_script_in_a_report_is_stored_as_is_and_rendered_escaped(client, admin_client):
    resource = _resource()
    user = _student()
    client.force_login(user)
    payload = "<script>alert(1)</script>"

    client.post(reverse("report_new"), _report_data("resource", resource.pk, payload))
    assert Report.objects.get().description == payload

    admin_content = admin_client.get("/admin/resources/report/").content.decode()
    assert payload not in admin_content
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in admin_content

    # The form echoes the text back when Report.save refuses it at the cap.
    _fill_submissions(user, reports=24)
    form_content = client.post(
        reverse("report_new"), _report_data("resource", resource.pk, payload)
    ).content.decode()
    assert "You can submit again on" in form_content
    assert payload not in form_content
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in form_content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_club_list_shows_only_approved_clubs_with_active_member_counts(client):
    approved = Club.objects.create(name="Approved Club", status=Club.Status.APPROVED)
    Club.objects.create(name="Pending Club", status=Club.Status.PENDING)
    Club.objects.create(name="Rejected Club", status=Club.Status.REJECTED, rejection_reason="No.")
    for i, status in enumerate(("active", "active", "requested", "removed")):
        ClubMembership.objects.create(user=_student(username=f"m{i}"), club=approved, status=status)

    content = client.get(reverse("club_list")).content.decode()

    assert "Approved Club" in content
    assert "2 members" in content
    assert "Pending Club" not in content
    assert "Rejected Club" not in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_club_list_empty_state(client):
    Club.objects.create(name="Pending Club")
    assert "No clubs have been approved yet." in client.get(reverse("club_list")).content.decode()


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_club_list_search_filters_by_name(client):
    Club.objects.create(name="Robotics Club", status=Club.Status.APPROVED)
    Club.objects.create(name="Chess Collective", status=Club.Status.APPROVED)

    content = client.get(reverse("club_list"), {"q": "robot"}).content.decode()

    assert "Robotics Club" in content
    assert "Chess Collective" not in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_club_list_search_with_no_matches_says_so(client):
    Club.objects.create(name="Robotics Club", status=Club.Status.APPROVED)

    content = client.get(reverse("club_list"), {"q": "chess"}).content.decode()

    assert 'No clubs match "chess"' in content
    assert "Robotics Club" not in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_nav_includes_a_clubs_link(client):
    content = client.get(reverse("map")).content.decode()
    assert f'class="cc-clubs-link" href="{reverse("club_list")}"' in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_register_a_club_link_goes_through_sign_in_when_anonymous(client):
    """BUG-4: registration is reachable without typing a URL."""
    content = client.get(reverse("club_list")).content.decode()
    assert 'href="/accounts/login/?next=/clubs/register/"' in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_register_a_club_link_goes_straight_to_the_form_when_signed_in(client):
    client.force_login(_student())
    content = client.get(reverse("club_list")).content.decode()
    assert 'href="/clubs/register/"' in content
    assert "?next=/clubs/register/" not in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_landing_page_no_longer_links_to_club_registration(client):
    """Register a club moved to being club_list-only (owner decision)."""
    assert "/clubs/register/" not in client.get("/").content.decode()


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_landing_page_shows_log_in_when_anonymous(client):
    content = client.get("/").content.decode()
    assert 'href="/accounts/login/?next=/"' in content
    assert ">Log in<" in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_landing_page_has_no_log_in_link_when_signed_in(client):
    client.force_login(_student())
    content = client.get("/").content.decode()
    assert ">Log in<" not in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_register_a_club_is_club_list_only_not_events_or_profile(client):
    """Register a club moved to being club_list-only (owner decision)."""
    assert "/clubs/register/" not in client.get("/events/").content.decode()
    client.force_login(_student())
    assert "/clubs/register/" not in client.get(reverse("profile")).content.decode()
    assert "/clubs/register/" in client.get(reverse("club_list")).content.decode()


@pytest.mark.django_db
@pytest.mark.parametrize("status", [Club.Status.PENDING, Club.Status.REJECTED])
def test_club_detail_is_404_unless_approved(client, status):
    club = Club.objects.create(name="Hidden Club", status=status)
    assert client.get(reverse("club_detail", args=[club.pk])).status_code == 404


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_club_detail_shows_member_count_and_the_viewers_own_status(client):
    from resources.clubs import seed_default_roles

    club = Club.objects.create(name="Robotics", status=Club.Status.APPROVED)
    seed_default_roles(club)
    president = _student(username="zelda-quux", first_name="Zelda")
    ClubMembership.objects.create(
        user=president, club=club, role=club.roles.get(rank=1), status="active"
    )
    requester = _student(username="req", first_name="Riley")
    ClubMembership.objects.create(user=requester, club=club)
    url = reverse("club_detail", args=[club.pk])

    anonymous = client.get(url).content.decode()
    assert "Robotics" in anonymous
    assert "1 member" in anonymous
    assert "You're" not in anonymous
    assert "Join request pending" not in anonymous
    # The officer list is public (feature/club-page-changes) — the
    # president's name shows, but never their username, and the full
    # roster (which would include the requester, if they were active) stays
    # hidden from a non-member.
    assert "Zelda" in anonymous
    assert "quux" not in anonymous

    client.force_login(president)
    assert "You're President" in client.get(url).content.decode()

    client.force_login(requester)
    content = client.get(url).content.decode()
    assert "Join request pending" in content
    assert "quux" not in content
    assert "Zelda" in content  # still just the public officer list


# ---------------------------------------------------------------------------
# Phase 6 club pages on Group D's views (Group B). Group D's club_detail view
# renders Group B's club_detail.html; its forms post to D's club_join,
# club_leave, club_approve_member, club_remove_member and club_add_member.
# Group B's own pages around it: the old members URL (a redirect to the
# Manage section), the transfer shell and the leave confirm page. Membership
# rules are Group D's and are tested in resources/test_club_membership.py;
# these tests check what students see and that the pages reach D's views.
# See docs/pipeline/group-b/08-integration-build-notes.md.
# ---------------------------------------------------------------------------


def _p6_club(status=Club.Status.APPROVED, name="Robotics"):
    """A club with the default roles and one person in each standing.

    Returns ``(club, people)`` where ``people`` maps president, vice,
    member, requester, removed, outsider and staff to users. The staff user
    has no membership. Rows are created directly (not through D's
    functions) only to set up a fixed starting state; every change under
    test goes through D's views.
    """
    from resources.clubs import seed_default_roles

    club = Club.objects.create(name=name, status=status)
    seed_default_roles(club)
    # No passwords: these tests sign in with force_login, and hashing a
    # password for several users per test made the suite ten times slower.
    User = get_user_model()
    people = {}
    for key, rank, member_status in (
        ("president", 1, ClubMembership.Status.ACTIVE),
        ("vice", 2, ClubMembership.Status.ACTIVE),
        ("member", 5, ClubMembership.Status.ACTIVE),
        ("requester", None, ClubMembership.Status.REQUESTED),
        ("removed", None, ClubMembership.Status.REMOVED),
    ):
        user = User.objects.create_user(
            username=f"{key}-{club.pk}", first_name=f"{key.title()}name"
        )
        ClubMembership.objects.create(
            user=user,
            club=club,
            role=club.roles.get(rank=rank) if rank else None,
            status=member_status,
        )
        people[key] = user
    people["outsider"] = User.objects.create_user(
        username=f"outsider-{club.pk}", first_name="Outsidername"
    )
    people["staff"] = User.objects.create_user(username=f"staff-{club.pk}", is_staff=True)
    return club, people


def _p6_rows():
    """A snapshot of every club and membership row, to prove nothing changed."""
    return (
        list(Club.objects.order_by("pk").values_list("pk", "name", "status")),
        list(
            ClubMembership.objects.order_by("pk").values_list(
                "pk", "user", "club", "role", "status"
            )
        ),
    )


def _p6_main(content):
    """The page's <main> element, without the nav or the messages' framing."""
    return content[content.index("<main>") : content.index("</main>")]


def _p6_status(user, club):
    return ClubMembership.objects.get(user=user, club=club).status


def _p6_manage(content):
    """The Manage section's markup, or "" when the page has none."""
    if 'id="manage"' not in content:
        return ""
    section = content[content.index('id="manage"') :]
    return section[: section.index("</section>")]


@pytest.mark.django_db
def test_club_urls_reach_group_ds_views_and_group_bs_helper_pages():
    from django.urls import resolve

    from resources import club_pages, views

    assert resolve("/clubs/1/").func is views.club_detail
    assert resolve("/clubs/1/join/").func is views.club_join
    assert resolve("/clubs/1/leave/").func is views.club_leave
    assert resolve("/reports/new/").func is views.submit_report
    assert resolve("/accounts/login/").func.view_class is views.StudentLoginView
    assert resolve("/clubs/1/leave/confirm/").url_name == "club_leave_confirm"
    assert resolve("/clubs/1/leave/confirm/").func is club_pages.club_leave_confirm
    assert resolve("/clubs/1/members/").func is club_pages.club_members
    assert resolve("/clubs/1/transfer/").func is club_pages.club_transfer


@pytest.mark.django_db
@pytest.mark.parametrize("viewer", [None, "member", "president"])
def test_old_members_url_redirects_to_the_manage_section(client, viewer):
    club, people = _p6_club()
    if viewer:
        client.force_login(people[viewer])
    response = client.get(reverse("club_members", args=[club.pk]))
    assert response.status_code == 302
    assert response["Location"] == f"/clubs/{club.pk}/#manage"


@pytest.mark.django_db
@pytest.mark.parametrize("page", ["club_members", "club_transfer", "club_leave_confirm"])
@pytest.mark.parametrize("status", [Club.Status.PENDING, Club.Status.REJECTED])
def test_club_helper_pages_are_404_for_a_club_that_is_not_approved(client, page, status):
    club, people = _p6_club(status=status)
    client.force_login(people["president"])
    assert client.get(reverse(page, args=[club.pk])).status_code == 404


@pytest.mark.django_db
@pytest.mark.parametrize("page", ["club_transfer", "club_leave_confirm"])
def test_club_helper_pages_send_anonymous_visitors_to_sign_in(client, page):
    club, _people = _p6_club()
    url = reverse(page, args=[club.pk])
    response = client.get(url)
    assert response.status_code == 302
    assert response["Location"] == f"/accounts/login/?next={url}"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "page", ["club_list", "club_members", "club_transfer", "club_leave_confirm"]
)
@pytest.mark.parametrize("viewer", [None, "member", "president", "staff"])
def test_group_b_club_pages_refuse_posts_and_change_no_rows(client, page, viewer):
    """Group B writes no POST handler for clubs: only D's views change rows."""
    club, people = _p6_club()
    if viewer:
        client.force_login(people[viewer])
    args = [] if page == "club_list" else [club.pk]
    before = _p6_rows()
    response = client.post(
        reverse(page, args=args),
        {"username": people["outsider"].username, "new_president": people["member"].pk},
    )
    assert response.status_code == 405
    assert _p6_rows() == before


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_club_page_offers_anonymous_visitors_sign_in_instead_of_join(client):
    club, _people = _p6_club()
    url = reverse("club_detail", args=[club.pk])
    content = client.get(url).content.decode()
    assert f'href="/accounts/login/?next={url}"' in content
    assert "Sign in to join" in content
    assert "Request to join" not in content
    assert "Leave club" not in content
    assert 'id="manage"' not in content
    assert "<form" not in _p6_main(content)


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_request_to_join_posts_to_group_d_and_shows_the_pending_state(client):
    club, people = _p6_club()
    outsider = people["outsider"]
    client.force_login(outsider)
    url = reverse("club_detail", args=[club.pk])
    join_url = reverse("club_join", args=[club.pk])

    content = client.get(url).content.decode()
    assert f'<form method="post" action="{join_url}"' in content
    assert "csrfmiddlewaretoken" in content
    assert '<button type="submit" class="cc-button">Request to join</button>' in content

    response = client.post(join_url)
    assert response.status_code == 302
    assert response["Location"] == url
    assert ClubMembership.objects.filter(user=outsider, club=club).count() == 1
    assert _p6_status(outsider, club) == ClubMembership.Status.REQUESTED

    content = client.get(url).content.decode()
    assert "Join request pending" in content
    assert join_url not in content

    client.post(join_url)
    assert ClubMembership.objects.filter(user=outsider, club=club).count() == 1


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_a_removed_member_can_ask_to_join_again(client):
    """Group D's request_to_join reuses a removed row, so the form shows again."""
    club, people = _p6_club()
    client.force_login(people["removed"])
    content = client.get(reverse("club_detail", args=[club.pk])).content.decode()
    assert f'action="{reverse("club_join", args=[club.pk])}"' in content
    assert "Join request pending" not in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_president_approves_a_request_from_the_manage_section(client):
    club, people = _p6_club()
    requester = people["requester"]
    client.force_login(people["president"])
    url = reverse("club_detail", args=[club.pk])
    approve_url = reverse("club_approve_member", args=[club.pk, requester.pk])

    manage = _p6_manage(client.get(url).content.decode())
    assert "Pending requests" in manage
    assert "Requestername" in manage
    assert f'<form method="post" action="{approve_url}"' in manage

    response = client.post(approve_url)
    assert response.status_code == 302
    assert _p6_status(requester, club) == ClubMembership.Status.ACTIVE

    client.force_login(requester)
    content = client.get(url).content.decode()
    assert "You're Member" in content
    assert f'href="{reverse("club_leave_confirm", args=[club.pk])}"' in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
@pytest.mark.parametrize("viewer", ["outsider", "requester", "removed", "staff"])
def test_non_active_viewers_see_officers_but_not_the_full_roster_or_manage(client, viewer):
    """Officers are public now (feature/club-page-changes: "I'd show
    officers and a member count to everyone"); the full roster is still
    member-only, and Manage is still officer-only. None of these four are
    an active member of the club."""
    club, people = _p6_club()
    client.force_login(people[viewer])
    content = client.get(reverse("club_detail", args=[club.pk])).content.decode()
    assert 'id="manage"' not in content
    assert "Presidentname" in content  # the officer list is public
    assert "Vicename" in content
    assert "Membername" not in content  # plain Member: not an officer, roster is hidden
    assert people["member"].username not in content
    # No Approve, Remove or Add form: all three post under /clubs/<id>/members/.
    assert f"/clubs/{club.pk}/members/" not in _p6_main(content)


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_anonymous_visitor_sees_officers_but_not_the_roster(client):
    club, _people = _p6_club()
    content = client.get(reverse("club_detail", args=[club.pk])).content.decode()
    assert "Presidentname" in content
    assert "Membername" not in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_a_plain_member_sees_the_full_roster_but_still_not_manage(client):
    """The key change: being an active member (any role) is now enough to
    see everyone on the roster — not just officers who can approve or
    manage members."""
    club, people = _p6_club()
    client.force_login(people["member"])
    content = client.get(reverse("club_detail", args=[club.pk])).content.decode()
    assert 'id="manage"' not in content
    assert "Presidentname" in content
    assert "Vicename" in content
    assert "Membername" in content
    assert people["member"].username in content
    # Still no Remove button — seeing the roster isn't the same as managing it.
    assert f"/clubs/{club.pk}/members/" not in _p6_main(content)


@pytest.mark.django_db
def test_a_plain_members_direct_approve_post_changes_nothing(client):
    """Group D's view decides: it redirects back with an error and changes no row."""
    club, people = _p6_club()
    client.force_login(people["member"])
    before = _p6_rows()
    response = client.post(
        reverse("club_approve_member", args=[club.pk, people["requester"].pk]), follow=True
    )
    assert response.redirect_chain[-1][0] == reverse("club_detail", args=[club.pk])
    assert _p6_rows() == before
    assert "You cannot approve join requests for this club." in response.content.decode()


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_vice_president_removes_a_member_but_never_the_president_or_themselves(client):
    """The roster (with its Remove buttons) now lives outside the Manage
    section — any active member can see it (feature/club-page-changes) —
    so this checks the whole page, not just _p6_manage()'s slice."""
    club, people = _p6_club()
    vice = people["vice"]
    client.force_login(vice)
    content = _p6_main(client.get(reverse("club_detail", args=[club.pk])).content.decode())

    assert "Members" in content

    def remove(key):
        return reverse("club_remove_member", args=[club.pk, people[key].pk])

    assert f'action="{remove("member")}"' in content
    assert f'action="{remove("president")}"' not in content
    assert f'action="{remove("vice")}"' not in content
    assert content.count(">Remove</button>") == 1

    response = client.post(remove("member"))
    assert response.status_code == 302
    assert _p6_status(people["member"], club) == ClubMembership.Status.REMOVED


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_add_member_uses_group_ds_form_and_shows_its_error(client):
    club, people = _p6_club()
    client.force_login(people["president"])
    url = reverse("club_detail", args=[club.pk])
    add_url = reverse("club_add_member", args=[club.pk])

    manage = _p6_manage(client.get(url).content.decode())
    assert f'<form method="post" action="{add_url}"' in manage
    assert 'name="username"' in manage

    response = client.post(add_url, {"username": people["outsider"].username})
    assert response.status_code == 302
    assert _p6_status(people["outsider"], club) == ClubMembership.Status.ACTIVE

    before = ClubMembership.objects.count()
    followed = client.post(add_url, {"username": "nobody-here"}, follow=True)
    assert ClubMembership.objects.count() == before
    assert "No student with that username." in followed.content.decode()


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_member_leaves_through_the_confirm_page(client):
    club, people = _p6_club()
    member = people["member"]
    client.force_login(member)
    confirm = client.get(reverse("club_leave_confirm", args=[club.pk]))
    assert confirm.status_code == 200
    content = confirm.content.decode()
    assert "Leave Robotics?" in content
    assert f'<form method="post" action="{reverse("club_leave", args=[club.pk])}"' in content
    assert '<button type="submit" class="cc-button">Leave club</button>' in content
    assert "Stay in the club" in content

    response = client.post(reverse("club_leave", args=[club.pk]))
    assert response.status_code == 302
    assert _p6_status(member, club) == ClubMembership.Status.REMOVED
    content = client.get(reverse("club_detail", args=[club.pk])).content.decode()
    assert f'action="{reverse("club_join", args=[club.pk])}"' in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_president_leaving_starts_succession(client):
    club, people = _p6_club()
    president = people["president"]
    client.force_login(president)
    assert client.get(reverse("club_leave_confirm", args=[club.pk])).status_code == 200
    followed = client.post(reverse("club_leave", args=[club.pk]), follow=True)
    assert _p6_status(president, club) == ClubMembership.Status.REMOVED
    club.refresh_from_db()
    assert club.awaiting_president_confirmation
    assert club.nominated_president_id == people["vice"].id
    assert "Awaiting a new president" in followed.content.decode()


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_leave_confirm_warns_a_president_their_role_is_lost_not_kept(client):
    """BUG-16: the generic 'you can ask to join again later' copy is
    actively misleading for a departing president — rejoining later means
    re-requesting as a brand-new member, not resuming the presidency."""
    club, people = _p6_club()
    client.force_login(people["president"])
    content = client.get(reverse("club_leave_confirm", args=[club.pk])).content.decode()
    assert "removes your role immediately" in content
    assert f'href="{reverse("club_transfer", args=[club.pk])}"' in content
    assert "You can ask to join again later" not in content

    client.force_login(people["member"])
    content = client.get(reverse("club_leave_confirm", args=[club.pk])).content.decode()
    assert "You can ask to join again later" in content
    assert "removes your role immediately" not in content


@pytest.mark.django_db
@pytest.mark.parametrize("viewer", ["outsider", "requester", "removed", "staff"])
def test_leave_confirm_redirects_anyone_who_is_not_an_active_member(client, viewer):
    club, people = _p6_club()
    client.force_login(people[viewer])
    response = client.get(reverse("club_leave_confirm", args=[club.pk]))
    assert response.status_code == 302
    assert response["Location"] == reverse("club_detail", args=[club.pk])


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_president_can_decline_a_pending_join_request(client):
    club, people = _p6_club()
    requester = people["requester"]
    client.force_login(people["president"])
    url = reverse("club_detail", args=[club.pk])
    decline_url = reverse("club_decline_member", args=[club.pk, requester.pk])

    manage = _p6_manage(client.get(url).content.decode())
    assert f'<form method="post" action="{decline_url}"' in manage
    assert manage.count(">Decline</button>") == 1

    response = client.post(decline_url)
    assert response.status_code == 302
    assert _p6_status(requester, club) == ClubMembership.Status.REMOVED

    manage = _p6_manage(client.get(url).content.decode())
    assert "No pending requests." in manage

    # A declined requester isn't stuck: they can ask again.
    client.force_login(requester)
    content = client.get(url).content.decode()
    assert f'action="{reverse("club_join", args=[club.pk])}"' in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_requester_can_withdraw_their_own_pending_request(client):
    club, people = _p6_club()
    requester = people["requester"]
    client.force_login(requester)
    url = reverse("club_detail", args=[club.pk])
    leave_url = reverse("club_leave", args=[club.pk])

    content = client.get(url).content.decode()
    assert f'<form method="post" action="{leave_url}"' in content
    assert (
        '<button type="submit" class="cc-button cc-button--quiet">Withdraw request</button>'
        in content
    )

    response = client.post(leave_url)
    assert response.status_code == 302
    assert _p6_status(requester, club) == ClubMembership.Status.REMOVED

    content = client.get(url).content.decode()
    assert f'action="{reverse("club_join", args=[club.pk])}"' in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
@pytest.mark.parametrize("viewer, has_link", [("president", True), ("vice", False)])
def test_transfer_link_shows_only_to_the_president(client, viewer, has_link):
    club, people = _p6_club()
    client.force_login(people[viewer])
    content = client.get(reverse("club_detail", args=[club.pk])).content.decode()
    assert (f'href="{reverse("club_transfer", args=[club.pk])}"' in content) is has_link


@pytest.mark.django_db
@pytest.mark.parametrize(
    "viewer, expected",
    [
        ("outsider", 403),
        ("requester", 403),
        ("member", 403),
        ("vice", 403),
        ("staff", 403),  # no staff shortcuts on student pages
        ("president", 200),
    ],
)
def test_transfer_shell_is_for_the_president_only(client, viewer, expected):
    club, people = _p6_club()
    client.force_login(people[viewer])
    response = client.get(reverse("club_transfer", args=[club.pk]))
    assert response.status_code == expected
    if expected == 403:
        content = response.content.decode()
        assert "Membername" not in content
        assert "Vicename" not in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_transfer_page_lists_other_active_members_as_a_choice(client):

    club, people = _p6_club()
    client.force_login(people["president"])
    content = client.get(reverse("club_transfer", args=[club.pk])).content.decode()
    assert "Vicename" in content
    assert "Membername" in content
    assert "Presidentname" not in content  # can't hand it to the current president
    assert "Requestername" not in content  # not an active member
    assert f'action="{reverse("club_transfer_submit", args=[club.pk])}"' in content
    assert content.count('type="radio"') == 2
    assert "Coming soon" not in content
    assert f'href="/clubs/{club.pk}/#manage"' in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
@pytest.mark.parametrize("viewer", [None, "outsider", "member", "president", "vice"])
def test_club_pages_have_no_role_picker_and_no_succession_banner(client, viewer):
    club, people = _p6_club()
    if viewer:
        client.force_login(people[viewer])
    content = client.get(reverse("club_detail", args=[club.pk])).content.decode()
    assert "<select" not in content
    assert "Awaiting a new president" not in content
    assert "Pass it on" not in content


@pytest.mark.django_db
def test_succession_partial_renders_nominee_controls_when_flagged():
    from django.template.loader import render_to_string

    from resources.clubs import register_club

    president = get_user_model().objects.create_user(username="pres")
    club = register_club(user=president, name="Chess Club")
    shown = render_to_string(
        "resources/_succession_banner.html",
        {
            "club": club,
            "awaiting_president_confirmation": True,
            "is_nominee": True,
            "pass_candidates": [],
        },
    )
    assert "Awaiting a new president" in shown
    assert reverse("club_accept_nomination", args=[club.pk]) in shown
    assert "Accept" in shown
    banner_only = render_to_string(
        "resources/_succession_banner.html",
        {
            "club": club,
            "awaiting_president_confirmation": True,
            "is_nominee": False,
            "pass_candidates": [],
        },
    )
    assert "Awaiting a new president" in banner_only
    assert "Accept" not in banner_only


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
@pytest.mark.parametrize("page", ["club_detail", "club_transfer", "club_leave_confirm"])
def test_club_and_member_names_are_escaped(client, page):
    club, people = _p6_club(name="<b>Chess</b>")
    member = people["member"]
    member.first_name = "<i>Ann</i>"
    member.save()
    viewer = "member" if page == "club_leave_confirm" else "president"
    client.force_login(people[viewer])
    content = client.get(reverse(page, args=[club.pk])).content.decode()
    assert "<b>Chess</b>" not in content
    assert "&lt;b&gt;Chess&lt;/b&gt;" in content
    assert "<i>Ann</i>" not in content
    if page != "club_leave_confirm":
        assert "&lt;i&gt;Ann&lt;/i&gt;" in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_profile_my_clubs_links_to_club_pages_and_manage_where_allowed(client):
    led, people = _p6_club(name="Robotics")
    joined, _others = _p6_club(name="Chess")
    president = people["president"]
    ClubMembership.objects.create(
        user=president, club=joined, role=joined.roles.get(rank=5), status="active"
    )
    client.force_login(president)
    content = client.get(reverse("profile")).content.decode()
    assert f'<a href="/clubs/{led.pk}/">Robotics</a>' in content
    assert f'<a href="/clubs/{joined.pk}/">Chess</a>' in content
    assert f'href="/clubs/{led.pk}/#manage"' in content
    assert f'href="/clubs/{joined.pk}/#manage"' not in content
    assert "<select" not in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_profile_manage_link_follows_group_ds_rule_for_a_vice_president(client):
    club, people = _p6_club()
    client.force_login(people["vice"])
    assert f'href="/clubs/{club.pk}/#manage"' in client.get(reverse("profile")).content.decode()
    client.force_login(people["member"])
    assert f'href="/clubs/{club.pk}/#manage"' not in client.get(reverse("profile")).content.decode()


# ---------------------------------------------------------------------------
# Phase I integration (Group B): one view per URL, Group B's nav and login
# page over Group D's routes, and Near Me with Group D's parking pins.
# ---------------------------------------------------------------------------


def _all_url_patterns():
    """Every (route, name) in the project outside the admin, includes expanded."""
    from django.urls import URLPattern, URLResolver, get_resolver

    found = []

    def walk(patterns, prefix):
        for pattern in patterns:
            if isinstance(pattern, URLResolver):
                if pattern.namespace == "admin":
                    continue
                walk(pattern.url_patterns, prefix + str(pattern.pattern))
            elif isinstance(pattern, URLPattern):
                found.append((prefix + str(pattern.pattern), pattern.name))

    walk(get_resolver().url_patterns, "")
    return found


def test_no_two_url_patterns_share_a_path_or_a_name():
    patterns = _all_url_patterns()
    routes = [route for route, _name in patterns]
    names = [name for _route, name in patterns if name]
    assert len(routes) == len(set(routes)), sorted(r for r in routes if routes.count(r) > 1)
    assert len(names) == len(set(names)), sorted(n for n in names if names.count(n) > 1)


def test_group_b_urls_hold_no_login_logout_or_old_report_routes():
    from resources import urls as resources_urls

    routes = [str(pattern.pattern) for pattern in resources_urls.urlpatterns]
    assert not [r for r in routes if r.startswith(("accounts/", "report/"))]
    detail_routes = [r for r in routes if r.startswith("clubs/<int:") and r.count("/") == 2]
    assert detail_routes == ["clubs/<int:club_id>/"]


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
@pytest.mark.parametrize("url", ["/", "/map/", "/clubs/", "/accounts/login/"])
def test_nav_is_four_tabs_and_no_sign_in_register_or_report_links(client, url):
    import re

    content = client.get(url).content.decode()
    nav = content[content.index('<nav class="cc-nav"') : content.index("</nav>")]
    tabs = re.findall(r'class="cc-tab" href="([^"]+)"', nav)
    assert tabs == ["/map/", "/events/", "/saved/", "/profile/"]
    for link in ("/reports/new/", "/clubs/register/", "/accounts/login/"):
        assert f'href="{link}' not in nav


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_login_page_shows_the_demo_usernames_and_password(client):
    """Deliberate, documented tradeoff (see StudentLoginView's docstring and
    docs/pipeline/group-b-plus-d/05-phase6-join-leave-and-login-bug-report.md,
    BUG-3): a midterm demo shouldn't depend on reading setup.md, so the
    shared demo credentials are shown on this public, unauthenticated page."""
    from resources.seed_demo_data import TEST_ACCOUNT_PASSWORD

    call_command("seed_demo")
    usernames = list(
        get_user_model()
        .objects.filter(username__startswith="test-")
        .values_list("username", flat=True)
    )
    assert usernames  # the seed made test accounts to show
    content = client.get(reverse("login")).content.decode()
    # Phase 19h-1 kept the demo line as fine print and dropped the old
    # "Sign in with a test account provided by the team" sentence.
    assert "Demo accounts (fictional):" in content
    assert '<a class="cc-rd-link" href="/signup/">Create an account</a>' in content
    assert TEST_ACCOUNT_PASSWORD in content
    for username in usernames:
        assert username in content


@pytest.mark.django_db
def test_near_me_ranks_resources_only_with_parking_pins_on_the_map(client):
    building = _building()
    resource = _resource("Lobby seating", building=building)
    ParkingFacility.objects.create(
        name="Union Deck",
        facility_type=ParkingFacility.FacilityType.DECK,
        total_spaces=100,
        occupied_spaces=50,
        latitude=building.latitude,
        longitude=building.longitude,
    )
    response = client.get(reverse("near_me"), {"building": building.pk})
    assert response.status_code == 200
    results = response.json()["results"]
    assert [r["id"] for r in results] == [resource.pk]
    assert all("Union Deck" != r["name"] for r in results)


def _map_js_code():
    """map.js without its comments, so tests look only at what runs."""
    import re
    from pathlib import Path

    from django.conf import settings

    source = (Path(settings.BASE_DIR) / "static" / "resources" / "map.js").read_text("utf-8")
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.S)
    return re.sub(r"^\s*//.*$", "", source, flags=re.M)


def test_map_popups_show_parking_counts_only_from_the_availability_summary():
    """The payload keeps total_spaces (Group D's test checks it), but map.js
    never reads the raw counts: since Phase 8 it shows the simulated summary
    from parking_display (``availability``), so the "simulated" and "not
    tracked" rules live in one place. Phase 8 UI: test_phase8_parking_ui.py."""
    code = _map_js_code()
    assert "total_spaces" not in code
    assert "occupied_spaces" not in code
    assert "p.availability" in code


# ---------------------------------------------------------------------------
# Phase 5B (Group B+A): the tip form, favourite stars and the Saved view,
# wired against Group A's create_tip/favorites_for/toggle_favorite
# (resources/tips.py, resources/favorites.py). The notification bell is
# covered separately above.
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_resource_page_has_a_real_tip_form_for_a_signed_in_student(client):
    resource = _resource()
    client.force_login(_student())
    content = client.get(reverse("resource_detail", args=[resource.pk])).content.decode()
    main = _p6_main(content)
    assert "Leave a tip" in main
    assert f'<form method="post" action="{reverse("submit_tip", args=[resource.pk])}"' in main
    for signal in ("empty", "moderate", "full"):
        assert f'value="{signal}"' in main
    # Phase 10 task 7: "Recent reports" became the typed, filterable list.
    assert "Active tips" in main
    assert "No active tips right now." in main
    assert "Tips are anonymous" in main
    assert '<button type="submit" class="cc-button">Send tip</button>' in main


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_resource_page_prompts_anonymous_visitors_to_sign_in_to_tip(client):
    resource = _resource()
    content = client.get(reverse("resource_detail", args=[resource.pk])).content.decode()
    main = _p6_main(content)
    assert "Sign in</a> to leave a tip." in main
    assert "<form" not in main


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_submitting_a_tip_creates_it_and_redirects_to_the_resource(client):
    resource = _resource()
    student = _student()
    client.force_login(student)
    response = client.post(
        reverse("submit_tip", args=[resource.pk]),
        {
            "tip_type": "availability",
            "availability_signal": "full",
            "text": "No seats left.",
            "expiry": "default",
        },
    )
    assert response.status_code == 302
    assert response.url == reverse("resource_detail", args=[resource.pk])
    tip = Tip.objects.get(resource=resource)
    assert tip.user == student
    assert tip.availability_signal == "full"
    assert tip.text == "No seats left."


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_submit_tip_rejects_an_invalid_signal_without_crashing(client):
    resource = _resource()
    client.force_login(_student())
    response = client.post(
        reverse("submit_tip", args=[resource.pk]),
        {"availability_signal": "bogus", "text": ""},
    )
    assert response.status_code == 200
    assert not Tip.objects.filter(resource=resource).exists()


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_resource_page_lists_up_to_ten_newest_tips_with_no_author(client):
    resource = _resource()
    tipper = _student(username="tipper-5b")
    for i in range(12):
        Tip.objects.create(
            user=tipper, resource=resource, availability_signal="moderate", text=f"tip {i}"
        )
    latest = Tip.objects.create(
        user=tipper, resource=resource, availability_signal="full", text="Packed right now."
    )

    client.force_login(_student(username="viewer-5b"))
    content = client.get(reverse("resource_detail", args=[resource.pk])).content.decode()
    main = _p6_main(content)

    assert latest.get_availability_signal_display() in main
    assert "Packed right now." in main
    assert "tip 0" not in main  # 13 tips exist; only the 10 newest show, so the oldest is cut
    assert "tip 11" in main
    assert tipper.username not in main


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
@pytest.mark.parametrize("kind", ["building", "resource"])
def test_detail_pages_have_a_working_favourite_star_for_signed_in_students(client, kind):
    target = _building() if kind == "building" else _resource()
    student = _student()
    client.force_login(student)
    url = reverse(f"{kind}_detail", args=[target.pk])
    content = client.get(url).content.decode()
    assert 'class="cc-star cc-star--labelled"' in content
    assert ">Save</span>" in content

    response = client.post(
        reverse("favorite_toggle"), {"target_type": kind, "target_id": target.pk, "next": url}
    )
    assert response.status_code == 302
    assert Favorite.objects.filter(user=student, target_type=kind, target_id=target.pk).exists()

    content = client.get(url).content.decode()
    assert ">Saved</span>" in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
@pytest.mark.parametrize("kind", ["building", "resource"])
def test_detail_pages_offer_a_sign_in_link_for_the_star_when_anonymous(client, kind):
    target = _building() if kind == "building" else _resource()
    content = client.get(reverse(f"{kind}_detail", args=[target.pk])).content.decode()
    assert "Sign in to save places" in content


@pytest.mark.django_db
def test_favorite_toggle_works_for_parking(client):
    """Plan decision Q12: the parking-favourite UI hold lifts once A-3
    ships and the midterm has passed, both true now — favorite_toggle no
    longer singles parking out. Only the map's star uses this for parking
    today; the Saved page's parking section is still separate, future UI."""
    parking = ParkingFacility.objects.create(
        name="Deck",
        facility_type=ParkingFacility.FacilityType.DECK,
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
        total_spaces=10,
    )
    student = _student()
    client.force_login(student)
    response = client.post(
        reverse("favorite_toggle"), {"target_type": "parking", "target_id": parking.pk}
    )
    assert response.status_code == 302
    assert Favorite.objects.filter(
        user=student, target_type="parking", target_id=parking.pk
    ).exists()


@pytest.mark.django_db
def test_favorite_toggle_rejects_an_unsafe_next_url(client):
    """Same rule as _safe_notification_link: never redirect off-site."""
    resource = _resource()
    client.force_login(_student())
    response = client.post(
        reverse("favorite_toggle"),
        {"target_type": "resource", "target_id": resource.pk, "next": "https://evil.example/"},
    )
    assert response.status_code == 302
    assert response.url == "/"


@pytest.mark.django_db
def test_favorite_toggle_returns_json_when_asked_instead_of_redirecting(client):
    """map.js's fetch call sends Accept: application/json and reads the
    button's new state back from the body rather than following a
    redirect (B-5B task 3/4)."""
    resource = _resource()
    client.force_login(get_user_model().objects.create_user(username="fetcher"))

    response = client.post(
        reverse("favorite_toggle"),
        {"target_type": "resource", "target_id": resource.pk},
        HTTP_ACCEPT="application/json",
    )
    assert response.status_code == 200
    assert response.json() == {"favorited": True}

    response = client.post(
        reverse("favorite_toggle"),
        {"target_type": "resource", "target_id": resource.pk},
        HTTP_ACCEPT="application/json",
    )
    assert response.json() == {"favorited": False}


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_building_page_has_a_tip_form(client):
    """Phase 10 (master plan §11): buildings may receive tips now, replacing
    the design reference's "not tipped". The form posts to the building's
    own tip route."""
    building = _building()
    client.force_login(_student())
    content = client.get(reverse("building_detail", args=[building.pk])).content.decode()
    assert "Leave a tip" in content
    assert f'action="{reverse("submit_building_tip", args=[building.pk])}"' in content


def test_map_has_a_favourite_star_on_buildings_resources_and_parking():
    code = _map_js_code()
    # One in the resource popup, the building panel and the parking panel,
    # each wired to its own target type and id (B-5B task 4).
    assert 'starShell("resource", r.id)' in code
    assert 'starShell("building", b.id)' in code
    assert 'starShell("parking", p.id)' in code
    assert "data.favorite_toggle_url" in code
    assert 'disabled: ""' not in code


def test_map_lists_filtered_pins_as_text_even_with_no_search_query():
    """A category chip alone (no typed search) should list matching pins as
    text via renderResults(), not just leave the plain idle hint up —
    otherwise the only way to see what's tagged with a category is clicking
    pins on the map one at a time. Every call site that chooses between
    renderResults()/renderIdle() must check hasFilter(), not just query,
    since includes()/resourceMatchesQuery() already treat an empty query as
    matching everything (confirmed by the lack of a query-emptiness branch
    inside renderResults() itself, aside from its own no-results message)."""
    code = _map_js_code()
    # 4 original call sites (onFilterChange, closeOpenPanel, closeNearMe, the
    # search input handler) plus toggleEventsOnly's fall-through when the
    # Events toggle is switched back off (item 6).
    assert code.count("query || hasFilter()) renderResults();") == 5
    # No leftover call site still gating on query alone.
    assert "if (query) renderResults();" not in code


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
@pytest.mark.parametrize("url", ["/", "/map/", "/profile/"])
def test_bell_shows_beside_the_nav_only_when_signed_in(client, url):
    assert 'class="cc-bell"' not in client.get(url).content.decode()
    client.force_login(_student())
    content = client.get(url).content.decode()
    assert '<a class="cc-bell" href="/notifications/" aria-label="Notifications"' in content
    nav = content[content.index('<nav class="cc-nav"') : content.index("</nav>")]
    assert "/notifications/" not in nav
    assert nav.count('class="cc-tab"') == 4


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_bell_badge_counts_notifications_with_no_notification_state_row_as_all_unread(client):
    """No NotificationState row yet reads as "never opened the bell" —
    every notification counts (feature/notification-badge)."""
    user = _student()
    Notification.objects.create(user=user, type="club", message="One")
    Notification.objects.create(user=user, type="club", message="Two")
    client.force_login(user)

    content = client.get(reverse("map")).content.decode()

    assert '<span class="cc-bell-badge">2</span>' in content
    assert 'aria-label="Notifications, 2 unread"' in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_bell_badge_counts_only_notifications_after_notifications_seen_at(client):
    from resources.models import NotificationState

    user = _student()
    seen_at = timezone.now()
    NotificationState.objects.create(user=user, notifications_seen_at=seen_at)
    old = Notification.objects.create(user=user, type="club", message="Before")
    Notification.objects.filter(pk=old.pk).update(created_at=seen_at - datetime.timedelta(hours=1))
    Notification.objects.create(user=user, type="club", message="After")
    client.force_login(user)

    content = client.get(reverse("map")).content.decode()

    assert '<span class="cc-bell-badge">1</span>' in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_bell_badge_is_absent_when_there_is_nothing_unread(client):
    client.force_login(_student())
    content = client.get(reverse("map")).content.decode()
    assert "cc-bell-badge" not in content
    assert 'aria-label="Notifications"' in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_opening_the_bell_page_resets_the_unread_badge(client):
    from resources.models import NotificationState

    user = _student()
    Notification.objects.create(user=user, type="club", message="New")
    client.force_login(user)
    assert '<span class="cc-bell-badge">1</span>' in client.get(reverse("map")).content.decode()

    client.get(reverse("notifications"))

    assert "cc-bell-badge" not in client.get(reverse("map")).content.decode()
    assert NotificationState.objects.get(user=user).notifications_seen_at is not None


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_a_head_request_to_the_bell_page_does_not_reset_the_badge(client):
    """A safe method shouldn't have a side effect — only a real GET clears it."""
    from resources.models import NotificationState

    user = _student()
    Notification.objects.create(user=user, type="club", message="New")
    client.force_login(user)

    client.head(reverse("notifications"))

    assert not NotificationState.objects.filter(user=user).exists()


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_notifications_page_is_signed_in_only_and_read_only(client):
    response = client.get(reverse("notifications"))
    assert response.status_code == 302
    assert response.url == "/accounts/login/?next=/notifications/"

    client.force_login(_student())
    content = client.get(reverse("notifications")).content.decode()
    # Phase 19f C: the visible rail heading replaced the card head, and the
    # page's only form is "Mark all as read", which posts to its own route.
    assert "<h1>Notifications</h1>" in content
    assert "Nothing here yet." in content
    assert _p6_main(content).count("<form") == 1
    assert '<form method="post" action="/notifications/read/">' in content
    assert client.post(reverse("notifications")).status_code == 405


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_notifications_page_shows_the_20_newest_newest_first_and_pages_older():
    """Plan acceptance criterion (05-06-plan.md Phase 5C): with 45
    notifications, the page shows exactly the 20 newest, newest first;
    ?before=<20th's id> returns the next 20; ?before=<40th's id> returns
    the last 5 and "That's everything." An identical created_at on two
    rows doesn't duplicate or drop either (the id tie-break holds)."""
    from django.test import Client
    from django.utils import timezone

    user = _student(username="notify-5a")
    same_moment = timezone.now()
    notifications = [
        Notification.objects.create(user=user, type="club", message=f"Message {i}")
        for i in range(45)
    ]
    # Force two adjacent rows to share an identical created_at.
    Notification.objects.filter(pk__in=[notifications[10].pk, notifications[11].pk]).update(
        created_at=same_moment
    )

    client = Client()
    client.force_login(user)
    expected_order = list(
        Notification.objects.filter(user=user)
        .order_by("-created_at", "-id")
        .values_list("id", flat=True)
    )

    page1 = client.get(reverse("notifications"))
    rows1 = [r["notification"].id for r in page1.context["rows"]]
    assert rows1 == expected_order[:20]
    assert page1.context["has_more"] is True

    page2 = client.get(reverse("notifications"), {"before": rows1[-1]})
    rows2 = [r["notification"].id for r in page2.context["rows"]]
    assert rows2 == expected_order[20:40]
    assert page2.context["has_more"] is True

    page3 = client.get(reverse("notifications"), {"before": rows2[-1]})
    rows3 = [r["notification"].id for r in page3.context["rows"]]
    assert rows3 == expected_order[40:45]
    assert page3.context["has_more"] is False
    assert "That's everything." in page3.content.decode()

    # Every id appears exactly once across all three pages.
    assert sorted(rows1 + rows2 + rows3) == sorted(expected_order)


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_notifications_page_shows_only_the_signed_in_users_own_rows(client):
    user_a = _student(username="notify-a")
    user_b = _student(username="notify-b")
    mine = Notification.objects.create(user=user_a, type="club", message="For A only")
    Notification.objects.create(user=user_b, type="club", message="For B only")

    client.force_login(user_b)
    content = client.get(reverse("notifications")).content.decode()
    assert "For B only" in content
    assert "For A only" not in content

    # Can't see A's rows by paging with A's own notification id either.
    content = client.get(reverse("notifications"), {"before": mine.id}).content.decode()
    assert "For A only" not in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_notifications_page_escapes_messages_and_only_links_safe_urls(client):
    user = _student(username="notify-5b")
    Notification.objects.create(
        user=user, type="club", message="<b>bold</b> message", link_url="/clubs/3/"
    )
    Notification.objects.create(
        user=user, type="club", message="js link", link_url="javascript:alert(1)"
    )
    Notification.objects.create(
        user=user, type="club", message="scheme-relative link", link_url="//evil.example"
    )

    client.force_login(user)
    content = client.get(reverse("notifications")).content.decode()

    assert "<b>bold</b>" not in content
    assert "&lt;b&gt;bold&lt;/b&gt;" in content
    assert 'href="/clubs/3/"' in content
    assert "javascript:alert(1)" not in content
    assert "//evil.example" not in content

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
    ParkingFacility,
    Report,
    Resource,
    StudentProfile,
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
def test_map_page_query_count_does_not_grow_with_resources(client, django_assert_max_num_queries):
    """Categories are prefetched, so the page costs a fixed number of queries."""
    category = Category.objects.create(name="Food", icon_key="tools-kitchen-2")
    for i in range(20):
        resource = Resource.objects.create(
            name=f"Vending {i}", latitude=Decimal("35.3"), longitude=Decimal("-80.7")
        )
        resource.categories.add(category)
    with django_assert_max_num_queries(6):
        assert client.get(reverse("map")).status_code == 200


# register_club_view / register_club — regression coverage for the post-merge
# tester's findings: anonymous submission bypassed the rate limiter and left
# clubs with no president forever (BUG-1/BUG-2), and a same-name race crashed
# with an unhandled IntegrityError instead of the usual friendly error
# (BUG-3). See docs/pipeline/group-b-plus-d/04-post-merge-bug-report.md.


@pytest.mark.django_db
def test_register_club_view_rejects_anonymous_get(client):
    """An anonymous visitor is turned away with a message, not the form."""
    response = client.get(reverse("club_register"))
    assert response.status_code == 302
    assert response.url == reverse("landing")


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
    with django_assert_max_num_queries(3):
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

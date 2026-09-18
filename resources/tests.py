# Create your tests here.
"""Smoke tests proving the test harness, database and core models work, plus
Phase 2 Task 9 admin registration and click-on-a-map widget coverage.
"""

from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test.utils import override_settings
from django.urls import reverse

from resources.models import (
    Building,
    Category,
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

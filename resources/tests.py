# Create your tests here.
"""Smoke tests proving the test harness, database and core models work, plus
Phase 2 Task 9 admin registration and click-on-a-map widget coverage.
"""

from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test.utils import override_settings
from django.urls import reverse
from django.utils import timezone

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


@pytest.mark.django_db
def test_seed_demo_repairs_existing_category_and_resource_rows():
    """Re-running seed_demo must update drifted fields, not only skip duplicates.

    get_or_create leaves existing rows untouched, so a category whose
    rank_tier/icon_key were edited (or a resource missing its M2M categories)
    would otherwise stay wrong forever unless someone deleted the row first.
    """
    Category.objects.create(name="Rest", rank_tier=99, icon_key="wrong-icon")
    Resource.objects.create(
        name="Woodward Hall — 2nd floor lounge",
        latitude="35.307000",
        longitude="-80.735000",
    )

    call_command("seed_demo")

    rest = Category.objects.get(name="Rest")
    assert Category.objects.filter(name="Rest").count() == 1
    assert rest.rank_tier == 1
    assert rest.icon_key == "armchair"

    lounge = Resource.objects.get(name="Woodward Hall — 2nd floor lounge")
    assert Resource.objects.filter(name="Woodward Hall — 2nd floor lounge").count() == 1
    assert list(lounge.categories.values_list("name", flat=True)) == ["Rest"]


def test_env_example_allows_zero_config_sqlite_start():
    """A bare copy of .env.example must start Django locally without Postgres.

    DEBUG=True plus a commented DATABASE_URL is the documented SQLite path.
    The Postgres URL in the comment must match docs/setup.md's role name.
    """
    text = Path(".env.example").read_text(encoding="utf-8")
    assignments = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        assignments[key] = value

    assert assignments.get("DEBUG") == "True"
    assert "DATABASE_URL" not in assignments
    assert "postgres://campus_compass_user:" in text
    assert "postgres://campus_compass:" not in text


def test_render_build_seeds_demo_data():
    """The Render build must load seed data; migrate alone leaves an empty map."""
    text = Path("build.sh").read_text(encoding="utf-8")
    assert "manage.py seed_demo" in text


# --- Report admin queue (Phase 5 Task 6) -----------------------------------


def test_report_is_registered_in_admin():
    """Reports must appear in /admin/, not only exist as a model."""
    from django.contrib import admin

    assert Report in admin.site._registry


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
def test_admin_report_queue_filters_by_target_type(admin_client):
    """The report queue can be filtered by building / resource / parking."""
    user_model = get_user_model()
    reporter = user_model.objects.create_user(username="reporter")
    Report.objects.create(
        user=reporter,
        target_type=Report.TargetType.RESOURCE,
        target_id=1,
        description="Resource report only.",
    )
    Report.objects.create(
        user=reporter,
        target_type=Report.TargetType.BUILDING,
        target_id=1,
        description="Building report only.",
    )

    response = admin_client.get(
        reverse("admin:resources_report_changelist"),
        {"target_type__exact": Report.TargetType.RESOURCE},
    )
    assert response.status_code == 200
    content = response.content.decode()
    assert "Resource report only." in content
    assert "Building report only." not in content
    # Django admin renders list_filter choices as sidebar links / selects.
    changelist_html = admin_client.get(reverse("admin:resources_report_changelist"))
    filters = changelist_html.content.decode()
    assert "By target type" in filters or "target_type" in filters


# --- Phase 5 Task 7: combined submission rate limit ------------------------


def _make_report(user, description="report"):
    return Report.objects.create(
        user=user,
        target_type=Report.TargetType.RESOURCE,
        target_id=1,
        description=description,
    )


@pytest.mark.django_db
def test_twenty_sixth_submission_in_seven_days_is_rejected():
    """A 26th report inside the rolling week is refused and names when to retry."""
    from resources.rate_limit import SUBMISSION_CAP, SubmissionLimitExceeded

    user = get_user_model().objects.create_user(username="reporter")
    for i in range(SUBMISSION_CAP):
        _make_report(user, description=f"report {i}")

    with pytest.raises(SubmissionLimitExceeded) as excinfo:
        _make_report(user, description="one too many")

    err = excinfo.value
    assert "25" in str(err)
    assert "You can submit again" in str(err)
    assert err.retry_at is not None
    assert err.retry_at > timezone.now()
    assert Report.objects.filter(user=user).count() == SUBMISSION_CAP


@pytest.mark.django_db
def test_submissions_older_than_seven_days_do_not_count_against_the_cap():
    """The window is rolling: a report from 8 days ago frees a slot."""
    from resources.rate_limit import SUBMISSION_CAP, SUBMISSION_WINDOW

    user = get_user_model().objects.create_user(username="reporter")
    for i in range(SUBMISSION_CAP):
        _make_report(user, description=f"report {i}")

    oldest = Report.objects.filter(user=user).order_by("created_at").first()
    Report.objects.filter(pk=oldest.pk).update(
        created_at=timezone.now() - SUBMISSION_WINDOW - timedelta(days=1)
    )

    extra = _make_report(user, description="now allowed")
    assert extra.pk is not None
    assert Report.objects.filter(user=user).count() == SUBMISSION_CAP + 1


@pytest.mark.django_db
def test_rate_limit_is_per_user():
    """One student's 25 reports must not block a different student."""
    from resources.rate_limit import SUBMISSION_CAP

    user_model = get_user_model()
    alice = user_model.objects.create_user(username="alice")
    bob = user_model.objects.create_user(username="bob")
    for i in range(SUBMISSION_CAP):
        _make_report(alice, description=f"alice {i}")

    bob_report = _make_report(bob, description="bob's first")
    assert bob_report.pk is not None


@pytest.mark.django_db
def test_rate_limit_sums_every_registered_source(monkeypatch):
    """The cap is a shared pool: extra sources (tips, club registrations later)
    count toward the same 25, not a separate bucket."""
    from resources import rate_limit

    user = get_user_model().objects.create_user(username="reporter")
    now = timezone.now()
    fake_times = [now] * rate_limit.SUBMISSION_CAP

    def fake_source(counted_user, since):
        assert counted_user == user
        return fake_times

    monkeypatch.setattr(
        rate_limit,
        "SUBMISSION_SOURCES",
        [*rate_limit.SUBMISSION_SOURCES, fake_source],
    )

    from resources.rate_limit import SubmissionLimitExceeded

    with pytest.raises(SubmissionLimitExceeded):
        _make_report(user, description="blocked by other source")
    assert Report.objects.filter(user=user).count() == 0


# --- Phase 6 tasks 1-5: clubs, roles, membership, approval -----------------


@pytest.mark.django_db
def test_club_name_is_case_insensitively_unique():
    """'Chess Club' and 'chess club' cannot both exist, in any status."""
    Club.objects.create(name="Chess Club")
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Club.objects.create(name="chess club")


@pytest.mark.django_db
def test_register_club_is_pending_hidden_and_submitter_is_president():
    """Registration creates a pending, invisible club with a rank-1 president."""
    from resources.clubs import register_club, user_can_post_events

    user = get_user_model().objects.create_user(username="jordan")
    club = register_club(user=user, name="Chess Club")

    assert club.status == Club.Status.PENDING
    assert club.is_visible is False
    assert club not in Club.objects.visible()
    president = club.roles.get(rank=1)
    assert president.title == "President"
    membership = club.memberships.get(user=user)
    assert membership.role == president
    assert membership.status == ClubMembership.Status.ACTIVE
    assert user_can_post_events(user, club) is True
    titles = list(club.roles.order_by("rank").values_list("title", flat=True))
    assert titles == ["President", "Vice President", "Officer", "Treasurer", "Member"]


@pytest.mark.django_db
def test_duplicate_club_name_is_rejected_at_the_form_and_creates_no_row():
    from resources.clubs import DUPLICATE_CLUB_NAME_MESSAGE, register_club
    from resources.forms import ClubRegistrationForm

    user = get_user_model().objects.create_user(username="jordan")
    register_club(user=user, name="Chess Club")

    form = ClubRegistrationForm(data={"name": "CHESS CLUB"})
    assert form.is_valid() is False
    assert DUPLICATE_CLUB_NAME_MESSAGE in form.errors["name"][0]

    with pytest.raises(ValidationError):
        register_club(user=user, name="chess club")
    assert Club.objects.count() == 1


@pytest.mark.django_db
def test_one_user_can_belong_to_many_clubs_and_role_can_be_null():
    from resources.clubs import register_club

    user = get_user_model().objects.create_user(username="jordan")
    chess = register_club(user=user, name="Chess Club")
    hiking = register_club(user=user, name="Hiking Club")
    assert chess.memberships.filter(user=user).exists()
    assert hiking.memberships.filter(user=user).exists()

    other = get_user_model().objects.create_user(username="alex")
    membership = ClubMembership.objects.create(
        user=other,
        club=chess,
        role=None,
        status=ClubMembership.Status.REQUESTED,
    )
    assert membership.role_id is None


@pytest.mark.django_db
def test_approval_assigns_president_and_makes_club_visible():
    """Task 4: approval creates/assigns rank-1 president to the submitter."""
    from resources.clubs import approve_club, user_can_post_events

    submitter = get_user_model().objects.create_user(username="jordan")
    admin_user = get_user_model().objects.create_user(username="admin")
    club = Club.objects.create(name="Robotics", submitted_by=submitter, status=Club.Status.PENDING)
    assert club.roles.count() == 0
    assert club.memberships.count() == 0

    approve_club(club, approved_by=admin_user)

    club.refresh_from_db()
    assert club.status == Club.Status.APPROVED
    assert club.is_visible is True
    assert club in Club.objects.visible()
    assert club.approved_by == admin_user
    president = club.roles.get(rank=1)
    membership = club.memberships.get(user=submitter)
    assert membership.role == president
    assert membership.status == ClubMembership.Status.ACTIVE
    assert user_can_post_events(submitter, club) is True


@pytest.mark.django_db
def test_rejection_stays_hidden_and_requires_a_reason():
    from resources.clubs import reject_club

    submitter = get_user_model().objects.create_user(username="jordan")
    club = Club.objects.create(name="Robotics", submitted_by=submitter)

    with pytest.raises(ValidationError):
        reject_club(club, reason="   ")

    reject_club(club, reason="Too similar to an existing org.")
    club.refresh_from_db()
    assert club.status == Club.Status.REJECTED
    assert club.is_visible is False
    assert club not in Club.objects.visible()
    assert club.rejection_reason == "Too similar to an existing org."


@pytest.mark.django_db
def test_member_without_can_post_events_is_denied():
    """The helper Group B calls: plain members cannot post events."""
    from resources.clubs import register_club, user_can_post_events

    president = get_user_model().objects.create_user(username="jordan")
    member = get_user_model().objects.create_user(username="alex")
    club = register_club(user=president, name="Chess Club")
    member_role = club.roles.get(title="Member")
    ClubMembership.objects.create(
        user=member,
        club=club,
        role=member_role,
        status=ClubMembership.Status.ACTIVE,
    )

    assert user_can_post_events(president, club) is True
    assert user_can_post_events(member, club) is False
    assert user_can_post_events(None, club) is False


@pytest.mark.django_db
def test_club_registration_counts_toward_the_shared_rate_limit():
    from resources.clubs import register_club
    from resources.rate_limit import SUBMISSION_CAP, SubmissionLimitExceeded

    user = get_user_model().objects.create_user(username="jordan")
    for i in range(SUBMISSION_CAP):
        _make_report(user, description=f"report {i}")

    with pytest.raises(SubmissionLimitExceeded) as excinfo:
        register_club(user=user, name="Chess Club")
    assert "You can submit again" in str(excinfo.value)
    assert Club.objects.count() == 0


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_club_admin_queue_lists_pending_clubs(admin_client):
    submitter = get_user_model().objects.create_user(username="jordan")
    pending = Club.objects.create(name="Pending Club", submitted_by=submitter)
    Club.objects.create(
        name="Approved Club",
        submitted_by=submitter,
        status=Club.Status.APPROVED,
    )

    response = admin_client.get(reverse("admin:resources_club_changelist"))
    assert response.status_code == 200
    content = response.content.decode()
    assert "Pending Club" in content
    assert "Approved Club" in content

    filtered = admin_client.get(
        reverse("admin:resources_club_changelist"),
        {"status__exact": Club.Status.PENDING},
    )
    filtered_html = filtered.content.decode()
    assert pending.name in filtered_html
    assert "Approved Club" not in filtered_html


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_club_register_view_requires_login_and_creates_pending_club(client):
    response = client.get(reverse("club_register"))
    assert response.status_code == 302

    user = get_user_model().objects.create_user(username="jordan")
    client.force_login(user)
    get_ok = client.get(reverse("club_register"))
    assert get_ok.status_code == 200

    posted = client.post(reverse("club_register"), {"name": "Chess Club"})
    assert posted.status_code == 302
    club = Club.objects.get(name="Chess Club")
    assert club.status == Club.Status.PENDING
    assert club.submitted_by == user


@pytest.mark.django_db
def test_club_admin_form_requires_rejection_reason():
    from resources.forms import ClubAdminForm

    user = get_user_model().objects.create_user(username="jordan")
    club = Club.objects.create(name="Robotics", submitted_by=user)
    form = ClubAdminForm(
        data={
            "name": club.name,
            "status": Club.Status.REJECTED,
            "submitted_by": user.pk,
            "rejection_reason": "",
        },
        instance=club,
    )
    assert form.is_valid() is False
    assert "rejection_reason" in form.errors

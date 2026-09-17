# Create your tests here.
"""Smoke tests proving the test harness, database and core models work."""

import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.test.utils import override_settings

from resources.models import Category, Report, Resource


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

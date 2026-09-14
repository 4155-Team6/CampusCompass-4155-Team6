# Create your tests here.
"""Smoke tests proving the test harness, database and core models work."""

import pytest
from django.db import IntegrityError
from django.test.utils import override_settings

from resources.models import Category, Resource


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

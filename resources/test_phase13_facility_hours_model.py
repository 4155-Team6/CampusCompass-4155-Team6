"""Phase 13: Building.facility_hours_note, the facility's own published hours as text."""

from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from resources.models import FACILITY_HOURS_NOTE_MAX, Building

pytestmark = pytest.mark.django_db


def make_building(**extra):
    return Building.objects.create(
        name="Test Hall",
        campus_number="0001",
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
        building_type="academic",
        **extra,
    )


def test_the_note_is_nullable_and_empty_by_default():
    building = make_building()
    assert building.facility_hours_note is None
    building.full_clean()  # blank and null are both allowed


def test_a_note_of_exactly_500_characters_is_valid_and_501_is_not():
    building = make_building()
    building.facility_hours_note = "x" * FACILITY_HOURS_NOTE_MAX
    building.full_clean()
    building.facility_hours_note = "x" * (FACILITY_HOURS_NOTE_MAX + 1)
    with pytest.raises(ValidationError) as error:
        building.full_clean()
    assert "facility_hours_note" in error.value.message_dict
    assert "500" in error.value.message_dict["facility_hours_note"][0]


def test_the_limit_is_500():
    assert FACILITY_HOURS_NOTE_MAX == 500


def test_the_admin_form_shows_the_note_so_it_can_be_edited(admin_client):
    building = make_building()
    page = admin_client.get(f"/admin/resources/building/{building.pk}/change/")
    assert 'name="facility_hours_note"' in page.content.decode()

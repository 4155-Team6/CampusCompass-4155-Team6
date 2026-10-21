"""Phase 18 task 1 (Group A): Club.category, description, contact_email and
meeting_info, and the migration that backfills category = other."""

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command

from resources.models import Club
from resources.test_migration_helpers import migrate_to, migrate_to_latest

# The plan's list, in its order (docs/pipeline/shared/01-plan.md, Phase 18 task 1).
PLAN_CATEGORIES = [
    "academic",
    "arts",
    "cultural",
    "faith",
    "gaming",
    "outdoors",
    "professional",
    "service",
    "social",
    "sports",
    "other",
]


def test_category_choices_are_exactly_the_plans_list():
    assert Club.Category.values == PLAN_CATEGORIES


@pytest.mark.django_db
def test_a_new_club_defaults_to_other_with_blank_info():
    club = Club.objects.create(name="Chess Club")
    club.refresh_from_db()
    assert club.category == "other"
    assert (club.description, club.contact_email, club.meeting_info) == ("", "", "")


@pytest.mark.django_db
def test_every_category_value_is_accepted_and_an_unknown_one_is_not():
    club = Club(name="Hiking Society")
    for value in PLAN_CATEGORIES:
        club.category = value
        club.full_clean()
    club.category = "knitting"
    with pytest.raises(ValidationError) as caught:
        club.full_clean()
    assert "category" in caught.value.message_dict


@pytest.mark.django_db
@pytest.mark.parametrize(
    "email",
    ["board@club.example", ""],
)
def test_a_normal_or_blank_contact_email_is_valid(email):
    Club(name="Robotics", contact_email=email).full_clean()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "email",
    [
        "x?bcc=evil@y.com",
        "a@b.com&cc=c@d.com",
        "two@@signs.com",
        "has space@club.example",
        "tab\t@club.example",
    ],
)
def test_an_unsafe_contact_email_is_rejected_like_a_building_contact(email):
    with pytest.raises(ValidationError) as caught:
        Club(name="Robotics", contact_email=email).full_clean()
    assert "contact_email" in caught.value.message_dict


@pytest.mark.django_db
def test_the_demo_seed_fills_the_new_club_fields_with_the_seeds_own_names():
    call_command("seed_demo", "--full", verbosity=0)
    approved = Club.objects.filter(status=Club.Status.APPROVED)
    assert set(approved.values_list("category", flat=True)) == set(PLAN_CATEGORIES)
    assert not approved.filter(description="").exists()
    assert not approved.filter(contact_email="").exists()
    assert approved.exclude(meeting_info="").exists()


@pytest.mark.django_db(transaction=True)
def test_the_migration_backfills_existing_clubs_with_category_other():
    try:
        old_apps = migrate_to(("resources", "0019_clubannouncement"))
        OldClub = old_apps.get_model("resources", "Club")
        pk = OldClub.objects.create(name="Pre-existing Club", status="approved").pk
        assert not hasattr(OldClub, "category")

        new_apps = migrate_to(("resources", "0020_club_info_fields"))
        club = new_apps.get_model("resources", "Club").objects.get(pk=pk)
        assert club.category == "other"
        assert (club.description, club.contact_email, club.meeting_info) == ("", "", "")
        assert club.status == "approved"  # nothing else changed
    finally:
        migrate_to_latest()

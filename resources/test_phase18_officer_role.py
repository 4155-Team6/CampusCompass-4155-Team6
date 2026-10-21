"""Phase 18 task 2 (Group A): Officer gains can_edit_club_info (Treasurer keeps
it), existing Officer roles are updated by a data migration, and
``user_can_edit_club_info`` follows the existing permission pattern."""

import itertools

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser

from resources.clubs import (
    DEFAULT_CLUB_ROLES,
    add_member,
    approve_club,
    register_club,
    seed_default_roles,
    user_can_edit_club_info,
)
from resources.models import Club, ClubMembership, ClubRole
from resources.test_migration_helpers import migrate_to, migrate_to_latest

User = get_user_model()
_counter = itertools.count(1)

# title -> may edit club info (President/VP already could; plan: Officer gains it,
# Treasurer keeps it).
EXPECTED = {
    "President": True,
    "Vice President": True,
    "Officer": True,
    "Treasurer": True,
    "Member": False,
}


def make_user():
    return User.objects.create_user(username=f"p18role-{next(_counter)}")


def make_club():
    president = make_user()
    club = approve_club(
        register_club(user=president, name=f"Club {next(_counter)}"), approved_by=None
    )
    return club, president


def member_with(club, president, title):
    user = make_user()
    add_member(actor=president, club=club, user=user, role=club.roles.get(title=title))
    return user


def test_the_default_role_set_matches_the_plan_for_this_flag():
    got = {spec["title"]: spec["can_edit_club_info"] for spec in DEFAULT_CLUB_ROLES}
    assert got == EXPECTED


@pytest.mark.django_db
def test_a_new_clubs_officer_role_can_edit_club_info():
    club = Club.objects.create(name="Fresh Club")
    seed_default_roles(club)
    assert club.roles.get(title="Officer").can_edit_club_info is True
    assert {r.title: r.can_edit_club_info for r in club.roles.all()} == EXPECTED


@pytest.mark.django_db
@pytest.mark.parametrize("title,allowed", sorted(EXPECTED.items()))
def test_user_can_edit_club_info_per_role(title, allowed):
    club, president = make_club()
    user = president if title == "President" else member_with(club, president, title)
    assert user_can_edit_club_info(user, club) is allowed


@pytest.mark.django_db
def test_non_members_pending_requests_and_signed_out_visitors_cannot_edit():
    club, president = make_club()
    assert user_can_edit_club_info(make_user(), club) is False
    assert user_can_edit_club_info(AnonymousUser(), club) is False
    assert user_can_edit_club_info(None, club) is False
    officer = member_with(club, president, "Officer")
    ClubMembership.objects.filter(user=officer, club=club).update(
        status=ClubMembership.Status.REMOVED
    )
    assert user_can_edit_club_info(officer, club) is False


@pytest.mark.django_db
def test_an_officer_of_another_club_cannot_edit_this_one():
    club, president = make_club()
    other, other_president = make_club()
    officer = member_with(other, other_president, "Officer")
    assert user_can_edit_club_info(officer, other) is True
    assert user_can_edit_club_info(officer, club) is False


@pytest.mark.django_db(transaction=True)
def test_the_migration_updates_existing_officers_and_nothing_else():
    try:
        old_apps = migrate_to(("resources", "0020_club_info_fields"))
        Club_, Role = old_apps.get_model("resources", "Club"), old_apps.get_model(
            "resources", "ClubRole"
        )
        club = Club_.objects.create(name="Old Club", status="approved")
        before = {}
        for spec in DEFAULT_CLUB_ROLES:
            flags = {k: v for k, v in spec.items() if k not in ("title", "rank")}
            # What a club created before this change looks like: Officer cannot edit.
            if spec["title"] == "Officer":
                flags["can_edit_club_info"] = False
            role = Role.objects.create(club=club, title=spec["title"], rank=spec["rank"], **flags)
            before[role.pk] = (spec["title"], dict(flags))

        new_apps = migrate_to(("resources", "0021_officer_can_edit_club_info"))
        NewRole = new_apps.get_model("resources", "ClubRole")
        for pk, (title, flags) in before.items():
            row = NewRole.objects.get(pk=pk)
            expected = dict(flags)
            if title == "Officer":
                expected["can_edit_club_info"] = True
            for field, value in expected.items():
                assert getattr(row, field) is value, (title, field)
    finally:
        migrate_to_latest()


@pytest.mark.django_db(transaction=True)
def test_the_migration_is_idempotent_and_reversible():
    try:
        migrate_to(("resources", "0021_officer_can_edit_club_info"))
        migrate_to(("resources", "0020_club_info_fields"))  # reverse: no error
        apps = migrate_to(("resources", "0021_officer_can_edit_club_info"))  # again
        assert apps.get_model("resources", "ClubRole").objects.count() == 0
    finally:
        migrate_to_latest()
    assert ClubRole.objects.count() == 0

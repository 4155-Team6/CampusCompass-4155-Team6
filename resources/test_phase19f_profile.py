"""Phase 19f D: the Profile page, with an optional intro and an initials avatar color."""

import re

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.urls import reverse

from resources.clubs import approve_club, register_club
from resources.forms import ProfileDetailsForm
from resources.models import PROFILE_BIO_MAX, ProfileDetails

pytestmark = pytest.mark.django_db


def set_details(user, **fields):
    """Fill in the user's row. Every user gets one when saved (Phase 19h), so tests update it."""
    ProfileDetails.objects.filter(user=user).update(**fields)


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def user(client):
    account = get_user_model().objects.create_user(
        username="jkarr", password="pw", first_name="Jeremy", last_name="Karr"
    )
    client.force_login(account)
    return account


def profile(client):
    return client.get(reverse("profile")).content.decode()


# --- the card ---------------------------------------------------------------------------------


def test_the_signed_in_as_line_and_the_officer_tag_are_gone(client, user):
    admin = get_user_model().objects.create_user(username="admin2", password="pw")
    club = register_club(user=user, name="Chess Club")
    approve_club(club, approved_by=admin)  # the registrant is its president, an officer
    content = profile(client)
    assert "Signed in as" not in content and "Club officer" not in content
    assert "Test account" not in content and "jkarr ·" not in content
    assert "President" in content  # the role title stays where it was, as plain text
    assert not re.search(r'class="[^"]*(officer|badge)[^"]*"', content)


def test_the_card_shows_the_name_initials_and_an_edit_intro_link(client, user):
    content = profile(client)
    assert "<h1>Jeremy Karr</h1>" in content
    assert re.search(r'class="cc-avatar cc-avatar--accent" aria-hidden="true">JK<', content)
    assert f'href="{reverse("profile_edit")}">Edit intro</a>' in content
    assert "Add a short intro" in content


def test_initials_fall_back_to_the_username_for_an_account_without_names(client):
    account = get_user_model().objects.create_user(username="zed", password="pw")
    client.force_login(account)
    assert 'aria-hidden="true">ZE<' in profile(client)


def test_a_saved_bio_and_color_show_on_the_card(client, user):
    set_details(user, bio="CS junior. Chess club.", avatar_color="quiet")
    content = profile(client)
    assert "CS junior. Chess club." in content
    assert "cc-avatar cc-avatar--quiet" in content
    assert "Add a short intro" not in content
    assert f'href="{reverse("profile_edit")}">Edit intro</a>' in content  # still there with a bio


def test_a_bio_is_escaped_never_html(client, user):
    set_details(user, bio='<script>alert(1)</script><b onmouseover="x">hi</b>')
    content = profile(client)
    assert "<script>alert(1)</script>" not in content and "<b onmouseover" not in content
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in content


def test_the_theme_selector_and_the_existing_sections_are_still_there(client, user):
    content = profile(client)
    assert "data-theme-selector" in content
    for text in (
        "My clubs",
        "Clubs I registered",
        "Submissions this week",
        "Browse clubs",
        "Report a problem",
    ):
        assert text in content
    assert f'action="{reverse("logout")}"' in content


def test_the_event_reminder_and_tip_toggles_are_not_built(client, user):
    """No such setting exists, so there is nothing for a toggle to switch (reported in the PR)."""
    content = profile(client)
    assert "Event reminders" not in content and "Tips on saved places" not in content


def test_the_page_has_no_photo_upload(client, user):
    content = profile(client) + client.get(reverse("profile_edit")).content.decode()
    assert 'type="file"' not in content and "Upload photo" not in content


def test_signed_out_visitors_still_get_the_sign_in_prompt(client):
    content = client.get(reverse("profile")).content.decode()
    assert 'href="/accounts/login/?next=/profile/"' in content and "data-theme-selector" in content


# --- the edit page ---------------------------------------------------------------------------------


def test_edit_intro_shows_the_four_colors_as_labelled_radios_and_a_labelled_textarea(client, user):
    content = client.get(reverse("profile_edit")).content.decode()
    assert content.count('type="radio" name="avatar_color"') == 4
    for value in ("accent", "quiet", "food", "park"):
        assert f'value="{value}"' in content and f"cc-avatar--{value}" in content
    assert re.search(
        r'<label for="id_bio">Short intro <span[^>]*>\(optional\)</span></label>', content
    )
    assert f'maxlength="{PROFILE_BIO_MAX}"' in content and "Up to 160 characters." in content
    assert "<legend>Avatar color</legend>" in content


def test_saving_creates_the_details_then_updates_them(client, user):
    response = client.post(
        reverse("profile_edit"), {"bio": "  Hello   there ", "avatar_color": "food"}
    )
    assert response.status_code == 302 and response["Location"] == reverse("profile")
    details = ProfileDetails.objects.get(user=user)
    assert (details.bio, details.avatar_color) == ("Hello there", "food")
    client.post(reverse("profile_edit"), {"bio": "Changed", "avatar_color": "park"})
    assert ProfileDetails.objects.filter(user=user).count() == 1
    assert ProfileDetails.objects.get(user=user).bio == "Changed"


def test_the_form_remembers_what_is_saved(client, user):
    set_details(user, bio="Saved intro", avatar_color="quiet")
    content = client.get(reverse("profile_edit")).content.decode()
    assert "Saved intro" in content
    assert re.search(r'value="quiet"[^>]*checked', content)


def test_a_bio_of_160_characters_is_fine_and_161_is_refused(client, user):
    ok = client.post(
        reverse("profile_edit"), {"bio": "x" * PROFILE_BIO_MAX, "avatar_color": "accent"}
    )
    assert ok.status_code == 302
    too_long = client.post(
        reverse("profile_edit"), {"bio": "x" * (PROFILE_BIO_MAX + 1), "avatar_color": "accent"}
    )
    assert too_long.status_code == 200
    assert "at most 160 characters" in too_long.content.decode()
    assert ProfileDetails.objects.get(user=user).bio == "x" * PROFILE_BIO_MAX


def test_the_model_enforces_the_length_too():
    account = get_user_model().objects.create_user(username="m")
    details = ProfileDetails(user=account, bio="x" * 161)
    with pytest.raises(ValidationError) as error:
        details.full_clean()
    assert "bio" in error.value.message_dict


@pytest.mark.parametrize("bad", ["red", "#ff0000", "", "ACCENT", "accent; background:red", "<b>"])
def test_a_color_outside_the_four_is_refused(client, user, bad):
    form = ProfileDetailsForm({"bio": "hi", "avatar_color": bad})
    assert not form.is_valid() and "avatar_color" in form.errors
    response = client.post(reverse("profile_edit"), {"bio": "hi", "avatar_color": bad})
    assert response.status_code == 200 and ProfileDetails.objects.get(user=user).bio == ""


def test_the_model_refuses_a_color_outside_the_choices_too():
    account = get_user_model().objects.create_user(username="c")
    with pytest.raises(ValidationError) as error:
        ProfileDetails(user=account, avatar_color="red").full_clean()
    assert "avatar_color" in error.value.message_dict


def test_an_html_bio_is_stored_as_text_and_shown_escaped(client, user):
    client.post(
        reverse("profile_edit"), {"bio": "<img src=x onerror=alert(1)>", "avatar_color": "accent"}
    )
    assert ProfileDetails.objects.get(user=user).bio == "<img src=x onerror=alert(1)>"
    assert "<img src=x" not in profile(client)
    assert "<img src=x" not in client.get(reverse("profile_edit")).content.decode()


def test_the_edit_page_needs_sign_in_and_each_user_edits_only_their_own(client, user):
    from django.test import Client

    anonymous = Client().get(reverse("profile_edit"))
    assert anonymous.status_code == 302 and "/accounts/login/" in anonymous["Location"]
    other = get_user_model().objects.create_user(username="other", password="pw")
    set_details(other, bio="OTHERS-BIO")
    assert "OTHERS-BIO" not in client.get(reverse("profile_edit")).content.decode()
    client.post(reverse("profile_edit"), {"bio": "mine", "avatar_color": "accent"})
    assert ProfileDetails.objects.get(user=other).bio == "OTHERS-BIO"


def test_deleting_a_user_deletes_their_details():
    account = get_user_model().objects.create_user(username="gone")
    set_details(account, bio="bye")
    account.delete()
    assert not ProfileDetails.objects.filter(user_id=account.pk).exists()


# --- the migration and the seed ---------------------------------------------------------------------


def test_seeding_twice_leaves_profile_details_alone():
    call_command("seed_demo", "--full", verbosity=0)
    first = list(ProfileDetails.objects.order_by("pk").values())
    call_command("seed_demo", "--full", verbosity=0)
    # Every seeded user has exactly one row, and a second run changes none of them.
    assert list(ProfileDetails.objects.order_by("pk").values()) == first
    assert len(first) == get_user_model().objects.count() > 0


def test_the_migration_is_numbered_0025_and_adds_only_this_model():
    from pathlib import Path

    from django.conf import settings

    names = sorted(
        p.stem for p in (Path(settings.BASE_DIR) / "resources" / "migrations").glob("0*.py")
    )
    assert "0025_profiledetails" in names  # after 0024_building_facility_hours_note
    source = (
        Path(settings.BASE_DIR) / "resources" / "migrations" / "0025_profiledetails.py"
    ).read_text()
    assert (
        source.count("CreateModel") == 1 and "AddField" not in source and "AlterField" not in source
    )

"""Phase 20l: Edit intro (docs/redesign/Profile-Edit.dc.html): the live avatar header, large
radio cards, the "optional" label and the character count, with the same two fields and POST."""

import re
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.urls import reverse

from resources.models import PROFILE_BIO_MAX, ProfileDetails

pytestmark = pytest.mark.django_db
ROOT = Path(settings.BASE_DIR)


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def user(client):
    account = get_user_model().objects.create_user(
        "jkarr", password="pw", first_name="Jeremy", last_name="Karr"
    )
    client.force_login(account)
    return account


def edit(client):
    response = client.get(reverse("profile_edit"))
    assert response.status_code == 200
    return response.content.decode()


def test_the_header_shows_a_big_avatar_the_name_and_the_campus_id(client, user):
    html = edit(client)
    head = html[html.index('class="cc-edit-head"') : html.index("</fieldset>")]
    assert 'cc-avatar--accent cc-avatar--live" aria-hidden="true">JK<' in head
    assert "Jeremy Karr" in head
    campus_id = ProfileDetails.objects.get(user=user).campus_id
    assert f"Campus Compass ID {campus_id}" in head


def test_a_user_without_a_name_shows_the_username_and_username_initials(client):
    account = get_user_model().objects.create_user("plainjane", password="pw")
    client.force_login(account)
    html = edit(client)
    assert ">plainjane<" in html and ">PL<" in html


def test_the_header_avatar_starts_in_the_saved_color(client, user):
    ProfileDetails.objects.update_or_create(user=user, defaults={"avatar_color": "food"})
    assert "cc-avatar--food cc-avatar--live" in edit(client)


def test_a_failed_save_keeps_the_picked_color_in_the_header(client, user):
    response = client.post(reverse("profile_edit"), {"bio": "x" * 400, "avatar_color": "quiet"})
    assert response.status_code == 200
    assert "cc-avatar--quiet cc-avatar--live" in response.content.decode()


def test_the_color_cards_are_four_radios_in_a_group_with_a_photo_note(client, user):
    html = edit(client)
    group = html[html.index('class="cc-avatar-choice"') : html.index("</fieldset>")]
    assert re.findall(r'type="radio" name="avatar_color" value="(\w+)"', group) == [
        "accent",
        "quiet",
        "food",
        "park",
    ]
    assert "Photo upload is not available yet." in group and group.count("cc-avatar--sample") == 4


def test_the_css_restyles_the_header_avatar_for_each_color_with_no_script():
    css = (ROOT / "static/css/account-pages.css").read_text()
    for value in ("accent", "quiet", "food", "park"):
        assert f'.cc-profile-edit:has(input[value="{value}"]:checked) .cc-avatar--live' in css


def test_the_intro_label_says_optional_and_the_box_is_described_by_its_help(client, user):
    html = edit(client)
    assert 'Short intro <span class="cc-muted cc-optional">(optional)</span>' in html
    box = re.search(r"<textarea[^>]*>", html).group(0)
    assert 'aria-describedby="id_bio-help"' in box and f'maxlength="{PROFILE_BIO_MAX}"' in box
    assert 'id="id_bio-help"' in html


@pytest.mark.parametrize(
    "bio,count", [("", 0), ("CS senior.", 10), ("x" * PROFILE_BIO_MAX, PROFILE_BIO_MAX)]
)
def test_the_counter_is_right_on_load_without_javascript(client, user, bio, count):
    ProfileDetails.objects.update_or_create(user=user, defaults={"bio": bio})
    html = edit(client)
    assert f"<span data-bio-count>{count}</span> / {PROFILE_BIO_MAX}" in html


def test_after_a_failed_save_the_counter_counts_what_was_typed(client, user):
    too_long = "y" * (PROFILE_BIO_MAX + 40)
    html = client.post(
        reverse("profile_edit"), {"bio": too_long, "avatar_color": "accent"}
    ).content.decode()
    assert f"<span data-bio-count>{len(too_long)}</span>" in html


def test_the_script_only_follows_the_count_and_writes_text(client, user):
    source = (ROOT / "static/resources/profile-edit.js").read_text()
    assert 'getElementById("id_bio")' in source and "data-bio-count" in source
    assert 'addEventListener("input"' in source and "textContent" in source
    assert "innerHTML" not in source
    assert "profile-edit.js" in edit(client)


def test_the_breadcrumb_save_and_cancel_are_real_links_and_buttons(client, user):
    html = edit(client)
    assert f'<a href="{reverse("profile")}">Profile</a>' in html and "<li>Edit intro</li>" in html
    assert '<button type="submit" class="cc-btn cc-btn--primary">Save</button>' in html
    assert f'<a class="cc-btn" href="{reverse("profile")}">Cancel</a>' in html


def test_saving_still_posts_the_same_two_fields_and_returns_to_the_profile(client, user):
    form = edit(client)
    form = form[form.index('<form method="post"') : form.index("</form>")]
    assert sorted(set(re.findall(r'<(?:input|textarea)[^>]*name="(\w+)"', form))) == [
        "avatar_color",
        "bio",
        "csrfmiddlewaretoken",
    ]
    response = client.post(reverse("profile_edit"), {"bio": "Hello", "avatar_color": "park"})
    assert response.status_code == 302 and response["Location"] == reverse("profile")
    details = ProfileDetails.objects.get(user=user)
    assert (details.bio, details.avatar_color) == ("Hello", "park")


def test_an_unknown_color_is_still_refused(client, user):
    response = client.post(reverse("profile_edit"), {"bio": "", "avatar_color": "rust"})
    assert response.status_code == 200
    assert ProfileDetails.objects.filter(user=user, avatar_color="rust").count() == 0

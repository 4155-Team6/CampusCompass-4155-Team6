"""Phase 19j: Theme, Friends, Study groups and Report a problem together on Profile, with Sign out
last. Extra entry points only: the nav and the other pages keep their links."""

import re

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def page(client):
    client.force_login(get_user_model().objects.create_user("jkarr", password="pw"))
    return client.get(reverse("profile")).content.decode()


def test_profile_has_the_theme_selector_and_the_three_links(page):
    assert page.count("data-theme-selector") == 1  # the shared include, not a copy
    assert "Match device follows your device." in page
    for name in ("friends", "study", "report_new"):
        assert f'<a href="{reverse(name)}">' in page


def test_the_four_controls_are_in_one_card_in_this_order(page):
    card = page[
        page.index('class="cc-shortcuts"') : page.index("</section>", page.index("cc-shortcuts"))
    ]
    positions = [
        card.index("data-theme-selector"),
        card.index(reverse("friends")),
        card.index(reverse("study")),
        card.index(reverse("report_new")),
    ]
    assert positions == sorted(positions)


def test_sign_out_comes_after_all_four_controls(page):
    sign_out = page.index(reverse("logout"))
    for marker in (
        "data-theme-selector",
        reverse("friends"),
        reverse("study"),
        reverse("report_new"),
    ):
        assert page.rindex(marker) < sign_out, marker
    assert page.count(reverse("logout")) == 1
    assert page.rstrip().count("Sign out") >= 1


def test_theme_is_no_longer_in_the_main_column(page):
    main = page[page.index("cc-profile-main") : page.index('class="cc-shortcuts"')]
    assert "data-theme-selector" not in main
    assert 'class="cc-actions"' not in main  # the old three buttons moved into the card


def test_the_links_are_real_anchors(page):
    for name in ("friends", "study", "report_new"):
        assert re.search(rf'<a href="{re.escape(reverse(name))}">', page)


def test_signed_out_profile_still_has_the_theme_selector(client):
    content = client.get(reverse("profile")).content.decode()
    assert "data-theme-selector" in content and "cc-shortcuts" not in content


def test_the_nav_and_other_pages_keep_their_links(client):
    client.force_login(get_user_model().objects.create_user("jkarr", password="pw"))
    assert reverse("study") in client.get(reverse("events")).content.decode()  # top nav
    assert reverse("friends") in client.get(reverse("study")).content.decode()
    assert reverse("report_new") in client.get(reverse("report_new")).content.decode()

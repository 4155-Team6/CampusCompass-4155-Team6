"""Phase 19b navigation: the top bar and the phone tab bar in templates/base.html
(docs/redesign/Main.dc.html), the Events | Study groups switch, and where Friends
went. Markup tests plus the CSS contract that makes one of the two bars visible."""

import re
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse

from resources.models import Notification

ROOT = Path(settings.BASE_DIR)
SITE = (ROOT / "static" / "css" / "site.css").read_text("utf-8")
MAP = (ROOT / "static" / "css" / "map.css").read_text("utf-8")
MAP_JS = (ROOT / "static" / "resources" / "map.js").read_text("utf-8")

_PLAIN_STATIC_STORAGE = override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
)

TOP_BAR = [
    ("/map/", "Resources"),
    ("/clubs/", "Clubs"),
    ("/events/", "Events"),
    ("/study/", "Study groups"),
    ("/saved/", "Saved"),
    ("/profile/", "Profile"),
]
TAB_BAR = [
    ("/map/", "Resources"),
    ("/events/", "Events"),
    ("/clubs/", "Clubs"),
    ("/saved/", "Saved"),
    ("/profile/", "Profile"),
]


def student(name="navstudent"):
    return get_user_model().objects.create_user(username=name)


def nav(content, css_class):
    start = content.index(f'<nav class="{css_class}"')
    return content[start : content.index("</nav>", start)]


def links(nav_html):
    """[(href, is_current, label, has_icon)] for every .cc-tab link in a nav."""
    found = []
    for match in re.finditer(r'<a class="cc-tab" href="([^"]+)"([^>]*)>(.*?)</a>', nav_html, re.S):
        href, rest, inner = match.groups()
        label = re.sub(r"<[^>]+>", "", re.sub(r"<svg.*?</svg>", "", inner, flags=re.S)).strip()
        icon = '<svg viewBox="0 0 24 24" aria-hidden="true"' in inner
        found.append((href, 'aria-current="page"' in rest, label, icon))
    return found


@pytest.fixture
def page(client, db):
    def get(url, signed_in=False):
        if signed_in:
            client.force_login(student())
        return client.get(url).content.decode()

    return get


# --- the top bar -------------------------------------------------------------------


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
@pytest.mark.parametrize("signed_in", [False, True])
def test_top_bar_is_explore_clubs_events_study_groups_saved_profile_with_icons(page, signed_in):
    bar = nav(page("/map/", signed_in), "cc-nav")
    found = links(bar)
    assert [(href, label) for href, _, label, _ in found] == TOP_BAR
    assert all(icon for *_, icon in found)  # an inline SVG on every link


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_the_brand_is_a_compass_in_a_rounded_tile_before_the_name(page):
    bar = nav(page("/map/"), "cc-nav")
    brand = bar[bar.index('<a class="cc-nav-brand"') : bar.index("</a>")]
    assert 'href="/"' in brand
    assert '<span class="cc-logo">' in brand
    assert '<circle cx="12" cy="12" r="9.5"/>' in brand  # the compass ring...
    assert 'd="m15.8 8.2-2.1 5.5-5.5 2.1 2.1-5.5z"' in brand  # ...and needle, from the board
    assert brand.index("cc-logo") < brand.index("Campus Compass")


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
@pytest.mark.parametrize("signed_in", [False, True])
def test_the_navs_have_no_sign_in_register_report_or_friends_links(page, signed_in):
    content = page("/map/", signed_in)
    for html in (nav(content, "cc-nav"), nav(content, "cc-tabbar")):
        for link in ("/accounts/login/", "/accounts/logout/", "/clubs/register/", "/reports/new/"):
            assert f'href="{link}' not in html
        assert 'href="/friends/' not in html  # Friends lives on the Study groups page


# --- the phone tab bar ---------------------------------------------------------------


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
@pytest.mark.parametrize("signed_in", [False, True])
def test_tab_bar_is_explore_events_clubs_saved_profile(page, signed_in):
    found = links(nav(page("/map/", signed_in), "cc-tabbar"))
    assert [(href, label) for href, _, label, _ in found] == TAB_BAR
    assert all(icon for *_, icon in found)


# --- the current page ------------------------------------------------------------------


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
@pytest.mark.parametrize(
    "url_name,top,tab",
    [
        ("map", "Resources", "Resources"),
        ("club_list", "Clubs", "Clubs"),
        ("events", "Events", "Events"),
        ("study", "Study groups", None),  # phones reach it from the Events switch
        ("saved", "Saved", "Saved"),
        ("profile", "Profile", "Profile"),
    ],
)
def test_aria_current_marks_exactly_the_current_link_in_each_bar(client, url_name, top, tab):
    client.force_login(student())
    content = client.get(reverse(url_name)).content.decode()
    for css_class, expected in (("cc-nav", top), ("cc-tabbar", tab)):
        current = [
            label for _, is_current, label, _ in links(nav(content, css_class)) if is_current
        ]
        assert current == ([expected] if expected else []), css_class


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_a_page_outside_the_nav_marks_nothing_current(client):
    client.force_login(student())
    content = client.get(reverse("friends")).content.decode()
    for css_class in ("cc-nav", "cc-tabbar"):
        assert not any(c for _, c, _, _ in links(nav(content, css_class)))


def test_the_url_names_and_paths_are_unchanged():
    expected = {
        "landing": "/",
        "map": "/map/",
        "club_list": "/clubs/",
        "events": "/events/",
        "study": "/study/",
        "saved": "/saved/",
        "profile": "/profile/",
        "notifications": "/notifications/",
        "friends": "/friends/",
        "session_create": "/study/new/",
    }
    assert {name: reverse(name) for name in expected} == expected


# --- the bell ----------------------------------------------------------------------------


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
@pytest.mark.parametrize("url", ["/", "/map/", "/profile/"])
def test_the_bell_follows_the_navs_before_main_and_only_when_signed_in(page, url):
    assert 'class="cc-bell"' not in page(url)
    content = page(url, signed_in=True)
    bell = content.index('<a class="cc-bell"')
    assert content.index('<nav class="cc-nav"') < content.index('<nav class="cc-tabbar"') < bell
    assert bell < content.index("<main>")  # the phone CSS selects `.cc-bell ~ main`
    for html in (nav(content, "cc-nav"), nav(content, "cc-tabbar")):
        assert "/notifications/" not in html  # a sibling of the navs, not one of their links
    assert 'aria-label="Notifications"' in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_the_bell_badge_shows_unread_updates_next_to_the_bell(client):
    user = student()
    Notification.objects.create(user=user, type="waitlist", message="You are on the waitlist.")
    Notification.objects.create(user=user, type="tip", message="A tip.")  # tips never count
    client.force_login(user)
    content = client.get(reverse("events")).content.decode()
    assert 'aria-label="Notifications, 1 unread"' in content
    assert '<span class="cc-bell-badge">1</span>' in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_the_nav_calls_it_study_groups_like_its_page_heading(client):
    content = client.get(reverse("study")).content.decode()
    assert "Study groups" in [label for _, _, label, _ in links(nav(content, "cc-nav"))]
    assert "<h1>Study groups</h1>" in content


# --- the CSS contract ---------------------------------------------------------------------------


def block(css, header):
    open_at = css.index("{", css.index(header))
    depth, i = 1, open_at + 1
    while depth:
        depth += {"{": 1, "}": -1}.get(css[i], 0)
        i += 1
    return css[open_at + 1 : i - 1]


def test_one_bar_is_shown_at_a_time_with_the_boards_760px_breakpoint():
    assert "display: none;" in block(SITE, ".cc-tabbar {")  # hidden by default (wide)
    phone = block(SITE, "@media (max-width: 759px)")
    assert "display: none;" in block(phone, ".cc-nav {")  # top bar gone on phones
    tabbar = block(phone, ".cc-tabbar {")
    assert "position: fixed;" in tabbar and "bottom: 0;" in tabbar and "display: flex;" in tabbar


def test_every_phone_breakpoint_moved_to_760px_together():
    for name, source in (("site.css", SITE), ("map.css", MAP), ("map.js", MAP_JS)):
        assert "720px" not in source and "721px" not in source, name
    assert "(max-width: 759px)" in MAP and "(max-width: 759px)" in MAP_JS
    assert "@media (min-width: 760px)" in SITE


def test_the_nav_height_is_the_boards_60px_on_wide_screens_and_64px_on_phones():
    assert "--cc-nav-height: 3.75rem;" in SITE
    assert "--cc-nav-height: 4rem;" in block(SITE, "@media (max-width: 759px)")


def test_links_have_visible_focus_and_the_active_one_uses_the_accent_tokens():
    focus = block(SITE, ".cc-tab:focus-visible,")
    assert "outline: 2px solid var(--accent);" in focus
    active = block(SITE, '.cc-tab[aria-current="page"] {')
    assert "background: var(--accent-bg);" in active and "color: var(--accent);" in active
    assert "background: var(--accent);" in block(SITE, ".cc-logo {")
    assert "color: var(--accent-ink);" in block(SITE, ".cc-logo {")

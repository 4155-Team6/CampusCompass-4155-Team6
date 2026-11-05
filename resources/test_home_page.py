"""The homepage ("/"): hero, sections, tutorial video, screenshots, footer."""

import html as htmllib
import re
import struct
from pathlib import Path

import pytest
from django.conf import settings as django_settings
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import resolve, reverse

from resources import home_page
from resources.home_page import valid_video_id

User = get_user_model()
STATIC = Path(django_settings.BASE_DIR) / "static"
CARD_TITLES = [
    "Near Me",
    "Crowd levels and tips",
    "Parking availability",
    "Clubs and events",
    "Study sessions and rooms",
    "Friends",
    "Saved places and notifications",
]
STEP_TITLES = [
    "Open the map or tap Near Me",
    "Check crowd levels and tips",
    "Join clubs, register for events or book a study room",
    "Sign in to save places and get reminders",
]
SECTIONS = [
    "What you can do",
    "How to use it",
    "For club officers",
    "Install it on your phone",
    "Watch the tutorial",
    "A look inside",
    "How it was built",
]


def home(user=None):
    client = Client()
    if user:
        client.force_login(user)
    return client.get("/")


def body(user=None):
    return htmllib.unescape(home(user).content.decode())


def main_of(html):
    return html.split("<main>")[1].split("</main>")[0]


# --- who sees what -------------------------------------------------------------------------


@pytest.mark.django_db
def test_visitors_get_the_homepage_and_signed_in_students_the_same_landing_without_sign_in_links():
    visitor = body()
    assert "Find the right spot on campus, right now." in visitor
    assert 'href="/accounts/login/?next=/"' in visitor and 'href="/signup/"' in visitor
    student = User.objects.create_user("homer", password="pw")
    signed_in = body(student)
    assert "Find the right spot on campus, right now." in signed_in
    assert ">Log in<" not in signed_in and ">Sign up<" not in signed_in
    assert 'href="/map/"' in signed_in and "Open the map" in signed_in


@pytest.mark.django_db
def test_the_root_url_is_the_home_view_and_every_other_url_still_resolves():
    assert resolve("/").func is home_page.home
    for name in (
        "map",
        "login",
        "signup",
        "club_list",
        "events",
        "study",
        "saved",
        "profile",
        "about",
        "logout",
    ):
        assert resolve(reverse(name)).url_name == name
    assert Client().get("/clubs/").status_code == 200


# --- the hero ------------------------------------------------------------------------------


@pytest.mark.django_db
def test_the_hero_text_is_in_the_html_not_in_the_image():
    html = body()
    hero = html.split('class="home-hero"')[1].split("</section>")[0]
    assert "UNC Charlotte · built by students" in hero
    assert re.search(r"<h1[^>]*>Find the right spot on campus, right now\.</h1>", hero)
    assert (
        "A place to sit out of the weather, food, a quiet study spot, parking and vending" in hero
    )
    assert "clubs, events and study rooms around you" in hero
    for label in ("Open the map", "Sign up", "Log in"):
        assert f">{label}<" in hero
    assert html.count("<h1") == 1


@pytest.mark.django_db
def test_the_hero_photo_is_a_decorative_sized_webp_and_the_hero_has_a_dark_fallback():
    hero = body().split('class="home-hero"')[1].split("</section>")[0]
    img = re.search(r'<img class="home-hero-img"[^>]*>', hero).group(0)
    assert 'alt=""' in img and 'width="1600"' in img and 'height="900"' in img
    assert (
        "hero-800.webp 800w" in img
        and "hero-1600.webp 1600w" in img
        and 'fetchpriority="high"' in img
    )
    css = (STATIC / "css" / "home.css").read_text()
    assert re.search(r"\.home-hero \{[^}]*background: #[0-9a-f]{6}", css, re.S)  # no image needed
    assert "home-hero-scrim" in css


def webp_size(path):
    data = path.read_bytes()
    assert data[:4] == b"RIFF" and data[8:12] == b"WEBP", f"{path.name} is not WebP"
    if data[12:16] == b"VP8 ":
        width, height = struct.unpack("<HH", data[26:30])
        return width & 0x3FFF, height & 0x3FFF
    if data[12:16] == b"VP8L":
        bits = struct.unpack("<I", data[21:25])[0]
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    raise AssertionError("unexpected WebP type")


def test_the_hero_images_are_webp_under_200_kb_with_the_sizes_the_markup_declares():
    big, small = STATIC / "images" / "hero-1600.webp", STATIC / "images" / "hero-800.webp"
    assert webp_size(big) == (1600, 900) and webp_size(small) == (800, 450)
    assert big.stat().st_size < 200 * 1024 and small.stat().st_size < 200 * 1024


@pytest.mark.django_db
def test_the_screenshots_are_webp_under_150_kb_with_real_alt_text_and_matching_sizes():
    section = body().split('id="home-look"')[1].split("</section>")[0]
    images = re.findall(r"<img ([^>]*)>", section)
    assert 1 <= len(images) <= 3
    for attrs in images:
        src = re.search(r'src="[^"]*static/(images/home/[^"]+)"', attrs).group(1)
        path = STATIC / src
        assert path.exists() and path.stat().st_size < 150 * 1024, src
        width, height = webp_size(path)
        assert f'width="{width}"' in attrs and f'height="{height}"' in attrs, src
        alt = re.search(r'alt="([^"]*)"', attrs).group(1)
        assert len(alt.split()) >= 6, f"alt text too thin for {src}"
        assert 'loading="lazy"' in attrs
    assert section.count("<figcaption>") == len(images)


# --- the sections ----------------------------------------------------------------------------


@pytest.mark.django_db
def test_all_seven_cards_the_cta_tile_and_four_steps_are_there():
    html = body()
    cards = html.split('id="home-do"')[1].split("</section>")[0]
    assert re.findall(r"<h3>([^<]+)</h3>", cards) == [*CARD_TITLES, "Ready to look around?"]
    assert cards.count("home-ico") == 7 and cards.count("<svg") == 7  # the app's own icons
    assert 'href="/map/"' in cards.split("Ready to look around?")[1]
    steps = html.split('id="home-how"')[1].split("</section>")[0]
    assert re.findall(r"<h3>([^<]+)</h3>", steps) == STEP_TITLES
    assert "confirmed email address is needed" in steps


@pytest.mark.django_db
def test_sections_come_in_the_requested_order_with_headings_in_order():
    html = body()
    positions = [html.index(f">{title}</h2>") for title in SECTIONS]
    assert positions == sorted(positions)
    headings = [int(level) for level in re.findall(r"<h([1-6])[ >]", main_of(html))]
    assert headings[0] == 1
    assert all(
        b - a <= 1 for a, b in zip(headings, headings[1:], strict=False)
    ), headings  # no skipped level


@pytest.mark.django_db
def test_officers_and_install_panels_have_their_content():
    html = body()
    assert (
        "Register a club and get it approved" in html and "Pin members-only announcements" in html
    )
    assert "Invite students" in html and "attendee list" in html
    assert "Safari" in html and "Add to Home Screen" in html and "Chrome or Brave" in html
    assert "/clubs/register/" not in html


@pytest.mark.django_db
def test_the_built_with_strip():
    strip = body().split('id="home-built"')[1].split("</section>")[0]
    for item in (
        "Django",
        "PostgreSQL",
        "Leaflet",
        "Render",
        "3,000+ automated tests",
        "5 groups working as one Scrum team",
    ):
        assert item in strip


@pytest.mark.django_db
def test_the_footer_has_the_project_line_and_the_four_links():
    footer = re.search(r'<footer class="cc-footer[^"]*">(.*?)</footer>', body(), re.S).group(1)
    assert "ITSC 4155 Software Development Projects · Team 6 · UNC Charlotte" in footer
    for label in ("Home", "Map", "About", "Log in"):
        assert f">{label}</a>" in footer
    student = User.objects.create_user("footy", password="pw")
    signed_in = re.search(
        r'<footer class="cc-footer[^"]*">(.*?)</footer>', body(student), re.S
    ).group(1)
    assert ">Log in<" not in signed_in and ">About</a>" in signed_in


# --- the tutorial video ------------------------------------------------------------------------


GOOD = "dQw4w9WgXcQ"


@pytest.mark.parametrize("value", [GOOD, "abc_DEF-123", "0123456789a"])
def test_valid_ids_are_accepted(value):
    assert valid_video_id(value) == value


@pytest.mark.parametrize(
    "value",
    [
        "",
        None,
        "short",
        GOOD + "x",
        " " + GOOD,
        GOOD + "\n",
        'abc"><script>',
        "abc def ghij",
        "https://youtu.be/" + GOOD,
        "dQw4w9WgXc/",
        "dQw4w9WgXc.",
        123456789012,
        ["dQw4w9WgXcQ"],
    ],
)
def test_anything_else_is_refused(value):
    assert valid_video_id(value) == ""


@pytest.mark.django_db
def test_a_valid_id_embeds_the_privacy_enhanced_player_with_a_title_and_lazy_loading(settings):
    settings.TUTORIAL_VIDEO_ID = GOOD
    html = body()
    iframe = re.search(r"<iframe[^>]*>", html).group(0)
    assert f'src="https://www.youtube-nocookie.com/embed/{GOOD}"' in iframe
    assert 'title="Campus Compass tutorial video"' in iframe and 'loading="lazy"' in iframe
    assert "coming soon" not in html.lower().replace("coming soon!", "")


@pytest.mark.django_db
@pytest.mark.parametrize(
    "value", ["", "nope", GOOD + "x", '"><script>alert(1)</script>', "javascript:alert(1)"]
)
def test_an_unset_or_invalid_id_shows_the_placeholder_and_never_renders_the_value(settings, value):
    settings.TUTORIAL_VIDEO_ID = value
    html = home().content.decode()
    assert "<iframe" not in html and "Video tutorial coming soon" in html
    if value:
        assert value not in html and htmllib.escape(value) not in html


@pytest.mark.django_db
def test_the_default_setting_is_empty_so_a_fresh_deploy_shows_the_placeholder():
    assert getattr(django_settings, "TUTORIAL_VIDEO_ID", "") == ""
    assert "Video tutorial coming soon" in body()


# --- rules for the page --------------------------------------------------------------------------


@pytest.mark.django_db
def test_no_inline_scripts_in_the_page_content():
    content = main_of(home().content.decode())
    assert "<script" not in content and " onclick=" not in content


@pytest.mark.django_db
def test_title_description_and_open_graph_tags():
    html = home().content.decode()
    assert re.search(r"<title>Campus Compass[^<]*</title>", html)
    assert re.search(r'<meta name="description" content="[^"]{80,}">', html)
    for prop in ("og:title", "og:description", "og:type", "og:url", "og:site_name"):
        assert f'property="{prop}"' in html, prop


@pytest.mark.django_db
def test_it_adds_no_queries_beyond_the_base_template():
    with CaptureQueriesContext(connection) as visitor:
        home()
    assert len(visitor) == 0
    user = User.objects.create_user("qcount", password="pw")

    def warm(path):
        client = Client()
        client.force_login(user)
        client.get(path)
        with CaptureQueriesContext(connection) as captured:
            client.get(path)
        return len(captured)

    assert warm("/") == warm("/about/")  # /about/ is static too: only the base template's work


def test_the_phone_mockup_is_decorative_and_hidden_below_820px():
    html = (Path(django_settings.BASE_DIR) / "templates" / "landing.html").read_text()
    assert 'class="home-phone" aria-hidden="true"' in html
    css = (STATIC / "css" / "home.css").read_text()
    assert re.search(r"\.home-phone \{\s*display: none;", css)
    assert "@media (min-width: 820px)" in css and "display: block;" in css


def test_hero_buttons_and_panel_buttons_are_44px_targets():
    css = (STATIC / "css" / "home.css").read_text()
    assert css.count("min-height: 2.75rem;") >= 3
    assert "repeat(auto-fit, minmax(min(240px, 100%), 1fr))" in css  # the card grid

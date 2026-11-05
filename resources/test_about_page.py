"""The public About page (/about/) and its footer link."""

import html as htmllib
import re

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import resolve, reverse
from django.views.generic import TemplateView

from resources import about_page, about_team
from resources.about_team import TEAM, Member

TASK_LETTERS = {letter for letter, _ in about_page.TASK_GROUPS}
User = get_user_model()


def problems(member) -> list[str]:
    """What is wrong with one team entry, or [] when it is complete. Used on the real list and, below,
    on made-up bad entries to show this check can fail."""
    found = []
    texts = [member.name, member.role, *member.groups, *member.in_charge]
    if any("todo" in text.lower() for text in texts):
        found.append("contains TODO")
    if not member.name.strip():
        found.append("no name")
    if not member.role.strip():
        found.append("no role")
    if not member.groups or any(group not in TASK_LETTERS for group in member.groups):
        found.append("no valid task group")
    if not member.in_charge or any(not item.strip() for item in member.in_charge):
        found.append("nothing in charge of")
    return found


def page(user=None):
    client = Client()
    if user:
        client.force_login(user)
    return client.get("/about/")


def text(response):
    return htmllib.unescape(response.content.decode())


# --- the team data -------------------------------------------------------------------


def test_the_team_list_is_complete_and_has_the_six_members():
    assert [m.name for m in TEAM] == [
        "Monkpeh Karr",
        "Duyen Bachu",
        "Smriti Bhemireddy",
        "Aditi Lakshminarayanan",
        "Marcus Conlon",
        "Tre Watson",
    ]
    assert [m.role for m in TEAM].count("Product Owner") == 1
    assert [m.role for m in TEAM].count("Scrum Master") == 1
    for member in TEAM:
        assert problems(member) == [], member.name


@pytest.mark.parametrize(
    "bad,reason",
    [
        (Member("A B", "Developer", ("A",), ("TODO: fill in",)), "contains TODO"),
        (Member("A B", "Developer", ("A",), ("see todo list",)), "contains TODO"),
        (Member("A B", "", ("A",), ("x",)), "no role"),
        (Member("A B", "Developer", (), ("x",)), "no valid task group"),
        (Member("A B", "Developer", ("Z",), ("x",)), "no valid task group"),
        (Member("A B", "Developer", ("A",), ()), "nothing in charge of"),
        (Member("A B", "Developer", ("A",), ("  ",)), "nothing in charge of"),
    ],
)
def test_the_completeness_check_catches_a_bad_entry(bad, reason):
    assert reason in problems(bad)


def test_no_email_or_personal_link_in_the_data_files():
    source = open(about_team.__file__).read() + open(about_page.__file__).read()
    assert not re.search(r"[\w.+-]+@[\w-]+\.\w+", source)
    assert "http" not in source and "mailto" not in source


def test_every_member_has_initials():
    assert [m.initials for m in TEAM] == ["MK", "DB", "SB", "AL", "MC", "TW"]


# --- the page ----------------------------------------------------------------------


@pytest.mark.django_db
def test_the_page_is_public_and_returns_200():
    response = page()
    assert response.status_code == 200
    assert "About Campus Compass" in text(response)


@pytest.mark.django_db
def test_it_renders_every_member_from_the_data_file():
    body = text(page())
    for member in TEAM:
        assert member.name in body and member.role in body
        for letter in member.groups:
            assert f"Group {letter}" in body
        for item in member.in_charge:
            assert item in body, (member.name, item)
    assert body.count("In charge of") == len(TEAM)


@pytest.mark.django_db
def test_a_member_added_to_the_list_shows_up(monkeypatch):
    extra = Member("Zed Example", "Developer", ("B",), ("A brand new thing",))
    monkeypatch.setattr(about_page, "TEAM", (*TEAM, extra))
    body = text(page())
    assert "Zed Example" in body and "A brand new thing" in body


@pytest.mark.django_db
def test_the_sections_the_brief_asks_for_are_there():
    body = text(page())
    for needle in (
        "ITSC 4155 Software Development Projects",
        "UNC Charlotte",
        "Team 6",
        "PWA",
        "How we worked",
        "Project timeline",
        "Scrum",
        "Black, Ruff",
        "four-stage agent pipeline",
        "understanding the code they submit",
    ):
        assert needle in body, needle
    for lane in ("To Do", "In Progress", "Review", "Test", "Done"):
        assert lane in body
    for _letter, name in about_page.TASK_GROUPS:
        assert name in body


@pytest.mark.django_db
def test_the_timeline_has_six_to_eight_dated_finished_milestones():
    assert 6 <= len(about_page.MILESTONES) <= 8
    body = text(page())
    for when, title, _ in about_page.MILESTONES:
        assert when in body and title in body
        assert re.search(r"\b2026\b", when)


@pytest.mark.django_db
def test_no_email_address_appears_on_the_page():
    body = page().content.decode()
    assert not re.search(r"[\w.+-]+@[\w-]+\.\w+", body)
    assert "mailto:" not in body


@pytest.mark.django_db
def test_it_links_to_home_and_the_map():
    body = page().content.decode()
    assert 'href="/"' in body and f'href="{reverse("map")}"' in body
    top = body.split('id="about-team"')[0]
    assert "Open the campus map" in top and "Back to home" in top  # in the header
    assert (
        body.count("Back to home") == 2 and body.count("Open the campus map") == 2
    )  # and at the end


@pytest.mark.django_db
def test_title_description_and_open_graph_tags():
    body = page().content.decode()
    assert "<title>About Campus Compass</title>" in body
    assert re.search(r'<meta name="description" content="[^"]{60,}">', body)
    for prop in ("og:title", "og:description", "og:type", "og:url", "og:site_name"):
        assert f'property="{prop}"' in body, prop
    assert 'property="og:url" content="http://testserver/about/"' in body


@pytest.mark.django_db
def test_it_adds_no_queries_beyond_the_base_template():
    with CaptureQueriesContext(connection) as visitor:
        page()
    assert len(visitor) == 0  # signed out: nothing at all
    user = User.objects.create_user("aboutuser", password="pw")

    def warm_queries(path):
        client = Client()
        client.force_login(user)
        client.get(path)  # the first request of a session loads its own state
        with CaptureQueriesContext(connection) as captured:
            client.get(path)
        return len(captured)

    # The same work as the plain home page, which is only the base template.
    assert warm_queries("/about/") == warm_queries("/")


# --- the footer ---------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/about/", "/", "/clubs/"])
def test_the_footer_has_an_about_link_signed_out_and_signed_in(path):
    user = User.objects.create_user("footeruser", password="pw")
    for viewer in (None, user):
        client = Client()
        if viewer:
            client.force_login(viewer)
        body = client.get(path).content.decode()
        footer = re.search(r'<footer class="cc-footer">(.*?)</footer>', body, re.S)
        assert footer, (path, viewer)
        assert f'<a href="{reverse("about")}">About</a>' in footer.group(1)


@pytest.mark.django_db
def test_the_footer_is_one_link_only():
    body = Client().get("/about/").content.decode()
    footer = re.search(r'<footer class="cc-footer">(.*?)</footer>', body, re.S).group(1)
    assert footer.count("<a ") == 1


# --- nothing else moved ------------------------------------------------------------------


@pytest.mark.django_db
def test_the_homepage_view_and_template_are_untouched():
    match = resolve("/")
    assert match.url_name == "landing"
    assert match.func.view_class is TemplateView
    assert match.func.view_initkwargs["template_name"] == "landing.html"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "name",
    [
        "landing",
        "map",
        "login",
        "signup",
        "club_list",
        "events",
        "study",
        "saved",
        "profile",
        "tips_feed",
        "near_me",
        "notifications_summary",
        "my_events",
        "my_room_bookings",
        "friends",
        "password_reset",
        "logout",
        "about",
    ],
)
def test_existing_urls_still_resolve(name):
    assert resolve(reverse(name)).url_name == name


@pytest.mark.django_db
def test_public_pages_still_return_200():
    client = Client()
    for path in ("/", "/map/", "/clubs/", "/accounts/login/", "/signup/", "/about/"):
        assert client.get(path).status_code == 200, path


@pytest.mark.django_db
def test_the_homepage_has_an_about_button_beside_the_other_buttons():
    body = Client().get("/").content.decode()
    actions = body.split('<div class="cc-actions">')[1].split("</div>")[0]
    assert (
        actions.index("Open the campus map")
        < actions.index("Browse clubs")
        < actions.index(">About<")
    )
    assert f'href="{reverse("about")}"' in actions

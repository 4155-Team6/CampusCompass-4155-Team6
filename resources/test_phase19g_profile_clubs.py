"""Phase 19g B: the Profile page's My clubs card (docs/redesign/Profile.dc.html)."""

import re

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from resources.clubs import add_member, approve_club, register_club, request_to_join
from resources.models import ClubMembership

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def make_user(name):
    return get_user_model().objects.create_user(username=name, password="pw")


def make_club(name, founder=None):
    founder = founder or make_user(f"{name.lower().replace(' ', '-')}-founder")
    club = register_club(user=founder, name=name)
    approve_club(club, approved_by=make_user(f"{name.lower().replace(' ', '-')}-admin"))
    return club, founder


@pytest.fixture
def me(client):
    account = make_user("me")
    client.force_login(account)
    return account


def my_clubs(client):
    content = client.get(reverse("profile")).content.decode()
    start = content.index("<h2>My clubs</h2>")
    return content[start : content.index("</section>", start)]


def row(section, club_name):
    begin = section.rindex('<li class="cc-clubrow">', 0, section.index(f">{club_name}</a>"))
    return section[begin : section.index("</li>", begin)]


def test_each_club_is_a_row_with_an_icon_a_link_and_a_role_line(client, me):
    club, founder = make_club("Chess Club")
    add_member(actor=founder, club=club, user=me, role=club.roles.get(title="Member"))
    html = row(my_clubs(client), "Chess Club")
    assert "cc-pi-tile cc-pi-tile--quiet" in html and "<svg" in html
    assert f'<a href="/clubs/{club.pk}/">Chess Club</a>' in html
    assert re.search(r'<span class="cc-muted">\s*Member\s*</span>', html)


def test_a_club_leader_gets_the_role_title_and_an_officer_pill(client, me):
    club, _ = make_club("Robotics Club", founder=me)  # the registrant becomes president
    html = row(my_clubs(client), "Robotics Club")
    assert "President" in html and '<span class="cc-tag cc-tag--accent">Officer</span>' in html


@pytest.mark.parametrize("title", ["Vice President", "Officer", "Treasurer"])
def test_every_role_that_can_manage_something_gets_the_officer_pill(client, me, title):
    club, founder = make_club(f"Club {title}")
    add_member(actor=founder, club=club, user=me, role=club.roles.get(title=title))
    html = row(my_clubs(client), f"Club {title}")
    assert title in html and ">Officer</span>" in html


def test_a_plain_member_gets_no_officer_pill_and_no_manage_link(client, me):
    club, founder = make_club("Film Society")
    add_member(actor=founder, club=club, user=me, role=club.roles.get(title="Member"))
    html = row(my_clubs(client), "Film Society")
    assert "Officer" not in html and "Pending" not in html and "#manage" not in html


def test_a_join_request_shows_request_pending_and_a_pending_pill_only(client, me):
    club, _ = make_club("Garden Club")
    request_to_join(user=me, club=club)
    html = row(my_clubs(client), "Garden Club")
    assert "Request pending" in html and '<span class="cc-tag cc-tag--food">Pending</span>' in html
    assert "Officer" not in html and "#manage" not in html


def test_manage_shows_only_for_clubs_the_existing_rule_allows(client, me):
    led, _ = make_club("Led Club", founder=me)
    other, founder = make_club("Other Club")
    add_member(actor=founder, club=other, user=me, role=other.roles.get(title="Member"))
    section = my_clubs(client)
    assert f'<a class="cc-manage-link" href="/clubs/{led.pk}/#manage">Manage</a>' in row(
        section, "Led Club"
    )
    assert "#manage" not in row(section, "Other Club")


def test_a_vice_president_gets_manage_because_the_rule_says_so_not_the_pill(client, me):
    club, founder = make_club("Vice Club")
    add_member(actor=founder, club=club, user=me, role=club.roles.get(title="Vice President"))
    assert f'href="/clubs/{club.pk}/#manage"' in row(my_clubs(client), "Vice Club")


def test_the_browse_clubs_link_the_empty_state_and_registered_clubs_stay(client, me):
    empty = my_clubs(client)
    assert 'href="/clubs/">Browse clubs</a>' in empty and "You're not in any clubs yet." in empty
    assert "cc-clubrow" not in empty
    mine, _ = make_club("Mine To Run", founder=me)
    content = client.get(reverse("profile")).content.decode()
    registered = content[content.index("<h2>Clubs I registered</h2>") :][:600]
    assert "Mine To Run" in registered and "Approved" in registered


def test_the_view_and_context_are_unchanged(client, me):
    response = client.get(reverse("profile"))
    for key in ("memberships", "manage_link_club_ids", "registered_clubs", "submissions_used"):
        assert key in response.context


def test_the_card_adds_no_queries_per_club_beyond_the_views_existing_manage_check(client, me):
    """The view already asks can_see_members for each club (two queries each: that is the existing
    behaviour, left alone as this PR does not change the view). The restyled rows read the role
    already loaded with each membership, so they add nothing on top of it."""

    def join(count, start):
        for index in range(count):
            club, founder = make_club(f"Club {start + index}")
            add_member(actor=founder, club=club, user=me, role=club.roles.get(title="Member"))

    join(2, 0)
    client.get(reverse("profile"))
    with CaptureQueriesContext(connection) as few:
        client.get(reverse("profile"))
    join(12, 2)
    with CaptureQueriesContext(connection) as many:
        client.get(reverse("profile"))
    assert ClubMembership.objects.filter(user=me).count() == 14
    assert len(many) - len(few) == 2 * 12


def test_the_my_clubs_styles_use_tokens_and_44px_links():
    from pathlib import Path

    from django.conf import settings

    css = (Path(settings.BASE_DIR) / "static" / "css" / "account-pages.css").read_text("utf-8")
    block = css[css.index("Profile: My clubs rows") :]
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", block)
    for selector in (".cc-clubrow-body > a {", ".cc-manage-link {"):
        assert re.search(r"min-height: 2\.75rem", block[block.index(selector) :][:300]), selector


@pytest.mark.parametrize(
    "flag",
    [
        "can_post_events",
        "can_post_announcements",
        "can_edit_club_info",
        "can_manage_members",
        "can_approve_members",
    ],
)
def test_any_single_management_permission_on_the_role_earns_the_officer_pill(client, me, flag):
    club, founder = make_club(f"Flag {flag}")
    role = club.roles.get(title="Member")
    setattr(role, flag, True)
    role.save()
    add_member(actor=founder, club=club, user=me, role=role)
    assert ">Officer</span>" in row(my_clubs(client), f"Flag {flag}")

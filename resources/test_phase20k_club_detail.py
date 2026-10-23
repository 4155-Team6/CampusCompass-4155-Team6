"""Phase 20k step 4: Club details per docs/redesign/Club-Detail.dc.html: breadcrumb, pills,
Announcements button, tab order and labels, officer role pills and the Officer view card."""

import re

import pytest
from django.urls import reverse

from resources.models import Club, ClubMembership
from resources.test_phase18_club_page import make_club, page, plain_static_files  # noqa: F401

pytestmark = pytest.mark.django_db


def header(html):
    return html[html.index('class="cc-club-head"') : html.index("</header>")]


def aside(html):
    return html[html.index('<aside class="cc-club-aside"') : html.index("</aside>")]


def test_the_page_opens_with_a_clubs_breadcrumb(client):
    club, _ = make_club("Robotics")
    html = page(client, club)
    start = html.index('<nav class="cc-crumbs"')
    crumbs = html[start : html.index("</nav>", start)]
    assert f'<a href="{reverse("club_list")}">Clubs</a>' in crumbs and "<li>Robotics</li>" in crumbs
    assert html.index("cc-crumbs") < html.index('class="cc-club-head"')


def test_the_header_has_a_category_pill_and_a_status_pill(client):
    club, people = make_club("Robotics", category="academic")
    head = header(page(client, club))
    assert '<span class="cc-pill cc-pill--acc">Academic</span>' in head
    assert '<span class="cc-pill cc-pill--rest">Approved</span>' in head


def test_a_pending_club_its_submitter_views_says_waiting_for_approval(client):
    club, people = make_club("Soon", status=Club.Status.PENDING)
    club.submitted_by = people["president"]
    club.save()
    head = header(page(client, club, people["president"]))
    assert "cc-pill--warn" in head and "Waiting for approval" in head and "Approved" not in head


@pytest.mark.parametrize("who", [None, "outsider", "member", "president"])
def test_everyone_gets_an_announcements_button_in_the_header(client, who):
    club, people = make_club("Robotics")
    head = header(page(client, club, people[who] if who else None))
    assert '<a class="cc-button cc-button--quiet" href="#announcements">Announcements</a>' in head


def test_the_tabs_are_about_events_announcements_members_then_manage(client):
    club, people = make_club("Robotics")
    html = page(client, club, people["president"])
    nav = html[
        html.index('class="cc-subtabs') : html.index("</nav>", html.index('class="cc-subtabs'))
    ]
    labels = re.findall(r'id="(\w+)-tab"', nav)
    assert labels == ["overview", "events", "announcements", "members", "manage"]
    assert re.search(r'id="overview-tab"[^>]*>About</a>', nav)


def test_officers_have_role_pills_with_the_president_in_the_accent(client):
    club, people = make_club("Robotics")
    box = aside(page(client, club, people["member"]))
    officers = box[box.index(">Officers<") :]
    assert re.search(r'cc-pill--acc">President<', officers)
    assert (
        re.search(r'cc-pill--quiet">Officer<', officers)
        and 'cc-pill--quiet">Treasurer<' in officers
    )


def test_the_officer_view_card_is_for_people_with_a_manage_tab_only(client):
    club, people = make_club("Robotics")
    for who in (None, "outsider", "member", "requester"):
        html = page(client, club, people[who] if who else None)
        assert "Officer view" not in html, who
    for who in ("president", "vice", "officer"):
        assert "Officer view" in aside(page(client, club, people[who])), who


def test_the_officer_view_card_links_to_post_event_requests_and_manage(client):
    club, people = make_club("Robotics")
    ClubMembership.objects.create(
        user=type(people["member"]).objects.create_user(username="asker"),
        club=club,
        status=ClubMembership.Status.REQUESTED,
    )
    card = aside(page(client, club, people["president"]))
    card = card[card.index("Officer view") :]
    assert f'href="{reverse("event_create_pick")}?club={club.pk}">Post event' in card
    assert 'href="#manage-requests">Requests (2)' in card  # the fixture's requester, plus this one
    assert 'href="#manage">Manage' in card


def test_without_pending_requests_the_card_has_no_requests_button(client):
    club, people = make_club("Robotics")
    ClubMembership.objects.filter(status=ClubMembership.Status.REQUESTED).delete()
    card = aside(page(client, club, people["president"]))
    assert "Requests (" not in card[card.index("Officer view") :]


def test_the_header_is_no_longer_the_green_banner():
    from pathlib import Path

    from django.conf import settings

    css = (Path(settings.BASE_DIR) / "static/css/site.css").read_text()
    block = css[css.index("\n.cc-club-head {") :][:400]
    assert "background: var(--accent)" not in block
    logo = css[css.index("\n.cc-club-logo {") :][:500]
    assert "border-radius: 50%" in logo


def test_an_officer_who_cannot_post_events_sees_no_post_event_button(client):
    club, people = make_club("Robotics")
    club.roles.filter(rank=3).update(can_post_events=False)  # still manages members
    card = aside(page(client, club, people["officer"]))
    assert "Officer view" in card
    assert "Post event" not in card[card.index("Officer view") :]

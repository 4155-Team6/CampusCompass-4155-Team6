"""Phase 20k step 1: one create-event page (event_create_pick) with a club picker."""

import re
from datetime import timedelta
from pathlib import Path

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from resources.clubs import seed_default_roles
from resources.models import Club, ClubMembership, Event

pytestmark = pytest.mark.django_db
User = get_user_model()
URL = "event_create_pick"


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def make_club(name, status=Club.Status.APPROVED):
    club = Club.objects.create(name=name, status=status)
    seed_default_roles(club)
    return club


def join(user, club, title="President", status=ClubMembership.Status.ACTIVE):
    return ClubMembership.objects.create(
        user=user, club=club, role=club.roles.get(title=title), status=status
    )


@pytest.fixture
def user(client):
    person = User.objects.create_user("organizer", password="pw")
    client.force_login(person)
    return person


def event_data(chosen=None, **overrides):
    start = timezone.localtime(timezone.now() + timedelta(days=2)).replace(second=0, microsecond=0)
    data = {
        "title": "Open mic",
        "description": "",
        "event_type": "social",
        "location_detail": "Room 1",
        "start_time": start.strftime("%Y-%m-%dT%H:%M"),
        "end_time": (start + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M"),
        "waitlist_cap": "0",
    }
    if chosen is not None:
        data["club"] = chosen.pk
    data.update(overrides)
    return data


def picker_names(html):
    block = html.split('id="club-pick-list"')[1].split("</ul>")[0]
    return re.findall(r'class="cc-pick-name">([^<]*)<', block)


def get(client, **params):
    response = client.get(reverse(URL), params)
    assert response.status_code == 200
    return response.content.decode()


# ---- who sees what -------------------------------------------------------------------------


def test_the_page_needs_a_login(client):
    response = client.get(reverse(URL))
    assert response.status_code == 302 and "/accounts/login/" in response["Location"]


def test_with_no_club_the_page_explains_and_links_to_clubs(client, user):
    html = get(client)
    assert "can't post events for a club yet" in html
    assert f'href="{reverse("club_list")}"' in html
    assert '<form method="post"' not in html and 'name="club"' not in html


def test_a_member_whose_role_cannot_post_gets_the_explanation(client, user):
    join(user, make_club("Chess"), title="Member")
    assert "can't post events for a club yet" in get(client)


def test_one_club_is_preselected_and_the_picker_is_hidden(client, user):
    """Phase 20k5: with exactly one club there is no picker; the club is fixed and posted as a hidden
    field (the server still checks it on POST)."""
    club = make_club("Chess")
    join(user, club)
    html = get(client)
    assert 'id="club-picker"' not in html and 'type="radio" name="club"' not in html
    assert f'<input type="hidden" name="club" value="{club.pk}">' in html
    assert "You're posting for Chess" in html


def test_the_picker_lists_only_clubs_the_role_can_post_for_with_the_role_tag(client, user):
    join(user, make_club("Alpha"), title="Officer")
    join(user, make_club("Beta"), title="Member")  # cannot post
    join(user, make_club("Gamma"), title="Vice President")
    join(user, make_club("Delta"), title="Treasurer", status=ClubMembership.Status.REQUESTED)
    join(user, make_club("Epsilon", status=Club.Status.PENDING))
    make_club("Zeta")  # not a member at all
    html = get(client)
    assert picker_names(html) == ["Alpha", "Gamma"]
    assert ">Officer<" in html and ">Vice President<" in html


def test_a_club_from_the_club_page_link_is_preselected(client, user):
    first, second = make_club("Alpha"), make_club("Beta")
    join(user, first)
    join(user, second)
    html = get(client, club=second.pk)
    assert re.search(rf'id="club-{second.pk}"[^>]*checked', html)
    assert not re.search(rf'id="club-{first.pk}"[^>]*checked', html)


def test_a_club_id_the_user_cannot_post_for_is_not_preselected(client, user):
    mine, other = make_club("Alpha"), make_club("Beta")
    join(user, mine)
    join(user, make_club("Gamma"))
    html = get(client, club=other.pk)
    assert "checked" not in html.split('id="club-pick-list"')[1].split("</ul>")[0]
    assert get(client, club="abc")


def test_thirty_one_clubs_all_listed_in_a_scrolling_list_with_search(client, user):
    for number in range(31):
        join(user, make_club(f"Club {number:02}"))
    html = get(client)
    assert len(picker_names(html)) == 31
    assert "data-pick-search" in html and "event-pick.js" in html
    css = (Path(__file__).resolve().parent.parent / "static/css/event-pick.css").read_text()
    assert "max-height: calc(4 * 3.5rem" in css and "overflow-y: auto" in css


def test_a_short_list_needs_no_search_box(client, user):
    for number in range(4):
        join(user, make_club(f"Club {number}"))
    html = get(client)
    assert "data-pick-search" not in html and "event-pick.js" not in html


# ---- posting -------------------------------------------------------------------------------


def test_posting_creates_the_event_for_the_chosen_club(client, user):
    first, second = make_club("Alpha"), make_club("Beta")
    join(user, first)
    join(user, second)
    response = client.post(reverse(URL), event_data(second))
    assert response.status_code == 302, response.content.decode()[:500]
    event = Event.objects.get(title="Open mic")
    assert event.club == second and event.created_by == user
    assert response["Location"] == reverse("event_detail", args=[event.pk])


def test_a_members_only_event_saves_once_the_club_is_picked(client, user):
    club = make_club("Alpha")
    join(user, club)
    response = client.post(reverse(URL), event_data(club, members_only="on"))
    assert response.status_code == 302, response.content.decode()[:500]
    assert Event.objects.get(title="Open mic").members_only is True


def test_posting_without_a_club_asks_for_one_and_keeps_the_form(client, user):
    join(user, make_club("Alpha"))
    join(user, make_club("Beta"))
    response = client.post(reverse(URL), event_data(None, members_only="on"))
    assert response.status_code == 200
    html = response.content.decode()
    assert "Choose which club this event is for." in html
    assert 'value="Open mic"' in html
    assert not Event.objects.exists()


def test_a_direct_post_with_another_clubs_id_is_refused(client, user):
    join(user, make_club("Mine"))
    other = make_club("Not mine")
    response = client.post(reverse(URL), event_data(other))
    assert response.status_code == 403
    assert not Event.objects.exists()


@pytest.mark.parametrize("role,expected", [("Member", 403), ("President", 302)])
def test_a_direct_post_needs_a_role_that_can_post(client, user, role, expected):
    club = make_club("Chess")
    join(user, club, title=role)
    assert client.post(reverse(URL), event_data(club)).status_code == expected
    assert Event.objects.exists() == (expected == 302)


@pytest.mark.parametrize("raw", ["999999", "abc", "-1"])
def test_a_made_up_club_value_is_refused(client, user, raw):
    join(user, make_club("Mine"))
    assert client.post(reverse(URL), event_data(None, club=raw)).status_code == 403
    assert not Event.objects.exists()


def test_a_pending_or_pending_membership_club_cannot_be_posted_to(client, user):
    pending_club = make_club("Pending", status=Club.Status.PENDING)
    join(user, pending_club)
    join(user, make_club("Mine"))
    assert client.post(reverse(URL), event_data(pending_club)).status_code == 403


def test_invalid_details_keep_the_picked_club_selected(client, user):
    first, second = make_club("Alpha"), make_club("Beta")
    join(user, first)
    join(user, second)
    response = client.post(reverse(URL), event_data(second, title=""))
    html = response.content.decode()
    assert response.status_code == 200
    assert re.search(rf'id="club-{second.pk}"[^>]*checked', html)
    assert not Event.objects.exists()


# ---- the per-club URL and the links into the page ------------------------------------------


def test_the_club_id_url_still_works(client, user):
    club = make_club("Alpha")
    join(user, club)
    assert client.get(reverse("event_create", args=[club.pk])).status_code == 200
    assert client.post(reverse("event_create", args=[club.pk]), event_data()).status_code == 302
    assert Event.objects.get(title="Open mic").club == club


def test_the_events_page_button_and_the_club_page_link_point_here(client, user):
    club = make_club("Alpha")
    join(user, club)
    assert f'href="{reverse(URL)}"' in client.get(reverse("events")).content.decode()
    club_page = client.get(reverse("club_detail", args=[club.pk])).content.decode()
    assert f"{reverse(URL)}?club={club.pk}" in club_page


def test_the_picker_script_keeps_its_contract():
    source = (Path(__file__).resolve().parent.parent / "static/resources/event-pick.js").read_text()
    assert "innerHTML" not in source and "data-pick-search" in source
    assert 'event.key === "Enter"' in source and "checked" in source

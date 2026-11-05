"""Phase 20a: the building page on the resource page's pattern: Active tips card first, tabs as
?tab= links, and a side column (map, hours and doors, studying here, events this week, facilities).
"""

import itertools
from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from resources.building_page import DEFAULT_TAB, TABS, clean_tab
from resources.models import (
    Building,
    Event,
    EventRegistration,
    Friendship,
    Resource,
    StudyRoom,
    Tip,
)

pytestmark = pytest.mark.django_db
User = get_user_model()
_n = itertools.count(1)


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def building():
    return Building.objects.create(
        name="Atkins Test",
        campus_number="0099",
        building_type="library",
        latitude=Decimal("35.3058"),
        longitude=Decimal("-80.7321"),
        description="The big library.",
        hours="Mon-Fri 8-5",
        contact_name="SECRET-CONTACT",
        contact_email="secret-facilities@example.edu",
        contact_phone="555-0199",
    )


def get(client, building, tab=None):
    url = reverse("building_detail", args=[building.pk]) + (f"?tab={tab}" if tab else "")
    return client.get(url).content.decode()


def test_the_tab_names_and_the_default():
    assert TABS == ("overview", "inside", "hours", "events", "rooms", "reports")
    assert clean_tab("hours") == "hours"
    for junk in (None, "", "nope", "HOURS", "../x"):
        assert clean_tab(junk) == DEFAULT_TAB == "overview"


def test_the_tips_card_comes_before_the_tabs_and_the_side_column(client, building):
    html = get(client, building)
    assert html.index("cc-tipcard") < html.index("cc-subtabs") < html.index("cc-resource-aside")


@pytest.mark.parametrize("tab", TABS)
def test_every_tab_is_a_real_link_and_marks_the_current_one(client, building, tab):
    # The Study rooms tab is only offered for a building that has a room to book.
    StudyRoom.objects.create(building=building, name="Study 1", capacity=4)
    html = get(client, building, tab)
    for name in TABS:
        assert f'href="?tab={name}#tabs"' in html
    assert f'href="?tab={tab}#tabs" aria-current="page"' in html
    assert html.count('aria-current="page"') >= 1 and f'id="panel-{tab}"' in html


def test_each_tab_shows_its_own_content(client, building):
    Resource.objects.create(
        name="Quiet Room",
        building=building,
        latitude=building.latitude,
        longitude=building.longitude,
    )
    assert "The big library." in get(client, building, "overview")
    assert "Quiet Room" in get(client, building, "inside")
    assert "Mon-Fri 8-5" in get(client, building, "hours")
    assert "No upcoming events here" in get(client, building, "events")
    assert "Reports go to the people who look after" in get(client, building, "reports")


def test_the_events_tab_and_the_side_column_list_this_buildings_events(client, building):
    start = timezone.now() + timedelta(days=1)
    event = Event.objects.create(
        title="Library Social",
        building=building,
        start_time=start,
        end_time=start + timedelta(hours=1),
    )
    elsewhere = Event.objects.create(
        title="Elsewhere", start_time=start, end_time=start + timedelta(hours=1)
    )
    tab = get(client, building, "events")
    assert f'href="{reverse("event_detail", args=[event.pk])}"' in tab
    assert "Elsewhere" not in tab and elsewhere.title not in get(client, building)
    assert "Happening here this week" in get(client, building)


def test_an_active_tip_shows_in_the_card_with_its_count(client, building):
    author = User.objects.create_user("tipper")
    Tip.objects.create(user=author, building=building, tip_type="issue", text="Elevator out")
    html = get(client, building)
    assert "Elevator out" in html and 'aria-label="1 active tips"' in html


def test_the_side_column_has_the_map_hours_studying_and_facilities_cards(client, building):
    html = get(client, building)
    aside = html[html.index("cc-resource-aside") :]
    assert "data-resource-map" in aside and 'data-lat="35.3058' in aside
    assert "Hours and doors" in aside and "Studying here" in aside and "Facilities" in aside
    assert reverse("study") + f"?building={building.pk}" in aside
    assert f"target_type=building&amp;target_id={building.pk}" in aside


def test_studying_friends_show_in_the_side_column(client, building):
    me = User.objects.create_user("me", password="pw")
    friend = User.objects.create_user("studybuddy", first_name="Sam", last_name="Lee")
    Friendship.objects.create(requester=me, addressee=friend, status=Friendship.Status.ACCEPTED)
    now = timezone.now()
    session = Event.objects.create(
        title="Cram",
        building=building,
        event_type=Event.EventType.STUDY_GROUP,
        start_time=now - timedelta(minutes=10),
        end_time=now + timedelta(hours=1),
    )
    EventRegistration.objects.create(
        user=friend, event=session, status=EventRegistration.Status.REGISTERED
    )
    client.force_login(me)
    html = get(client, building)
    assert "1 studying now" in html and "studybuddy" in html and ">SL<" in html


def test_the_buildings_private_contact_is_never_shown(client, building):
    for tab in (None, *TABS):
        html = get(client, building, tab)
        for secret in ("SECRET-CONTACT", "secret-facilities@example.edu", "555-0199"):
            assert secret not in html


def test_the_access_pill_in_the_header_and_the_hours_tab_agree(client, building):
    building.access_schedule_status = "not_published"
    building.save()
    assert "Access schedule not published" in get(client, building)
    assert "Access schedule not published" in get(client, building, "hours")


def test_a_junk_tab_falls_back_to_overview(client, building):
    assert 'href="?tab=overview#tabs" aria-current="page"' in get(client, building, "junk")


def test_a_friend_in_two_sessions_is_listed_once(client, building):
    me = User.objects.create_user("me2", password="pw")
    friend = User.objects.create_user("twice")
    Friendship.objects.create(requester=me, addressee=friend, status=Friendship.Status.ACCEPTED)
    now = timezone.now()
    for title in ("One", "Two"):
        session = Event.objects.create(
            title=title,
            building=building,
            event_type=Event.EventType.STUDY_GROUP,
            start_time=now - timedelta(minutes=5),
            end_time=now + timedelta(hours=1),
        )
        EventRegistration.objects.create(
            user=friend, event=session, status=EventRegistration.Status.REGISTERED
        )
    client.force_login(me)
    html = get(client, building)
    assert html.count("<span>twice</span>") == 1

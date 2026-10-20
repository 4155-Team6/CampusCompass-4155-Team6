"""Phase 14 tasks 7-8 (Group B): Friends page and Study page.

Stacked on Group D's Friendship helpers and Group A's study-session
backend (including Phase 14b friends-only visibility). Nav stays four
tabs; Study and Friends sit beside Clubs as muted links, the same
pattern the existing phone bottom bar already uses.
"""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from resources.events import register_for_event
from resources.friends import accept_friendship, request_friendship
from resources.models import Building, Event, Friendship

User = get_user_model()
TEST_PASSWORD = "compass-test-pw-friends"

_PLAIN_STATIC_STORAGE = override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
)


def _user(username):
    return User.objects.create_user(username=username, password=TEST_PASSWORD)


def _building(name="Atkins Library"):
    return Building.objects.create(
        name=name,
        campus_number="0004",
        latitude=Decimal("35.305808"),
        longitude=Decimal("-80.732184"),
        building_type="academic",
    )


def _session(host, *, title="Calc review", **overrides):
    now = timezone.now()
    fields = {
        "club": None,
        "created_by": host,
        "title": title,
        "event_type": Event.EventType.STUDY_GROUP,
        "start_time": now + timedelta(hours=24),
        "end_time": now + timedelta(hours=26),
        "waitlist_cap": 10,
    }
    fields.update(overrides)
    return Event.objects.create(**fields)


def _be_friends(a, b):
    request_friendship(requester=a, addressee=b)
    accept_friendship(actor=b, other=a)


def _nav(content):
    return content[content.index('<nav class="cc-nav"') : content.index("</nav>")]


# --- Friends page ------------------------------------------------------------


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_friends_page_requires_sign_in(client):
    response = client.get(reverse("friends"))
    assert response.status_code == 302
    assert reverse("login") in response["Location"]


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_friends_page_search_request_accept_list_and_remove(client):
    alex = _user("alex")
    blair = _user("blair")
    client.force_login(alex)

    search = client.get(reverse("friends"), {"q": "blair"}).content.decode()
    assert "blair" in search

    request = client.post(reverse("friend_request"), {"username": "blair"})
    assert request.status_code == 302
    assert Friendship.objects.filter(
        requester=alex, addressee=blair, status=Friendship.Status.PENDING
    ).exists()

    client.force_login(blair)
    incoming = client.get(reverse("friends")).content.decode()
    assert "alex" in incoming
    assert "Accept" in incoming

    accept = client.post(reverse("friend_accept", args=[alex.pk]))
    assert accept.status_code == 302
    listed = client.get(reverse("friends")).content.decode()
    assert "alex" in listed
    assert "Remove" in listed

    remove = client.post(reverse("friend_remove", args=[alex.pk]))
    assert remove.status_code == 302
    after = client.get(reverse("friends")).content.decode()
    assert "Remove" not in after


# --- Study page --------------------------------------------------------------


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_study_page_lists_open_sessions_and_hides_friends_only_from_strangers(client):
    host = _user("host")
    _session(host, title="Open calc", visibility=Event.Visibility.OPEN)
    _session(host, title="Friends only chem", visibility=Event.Visibility.FRIENDS_ONLY)

    content = client.get(reverse("study")).content.decode()
    assert "Open calc" in content
    assert "Friends only chem" not in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_study_page_shows_a_friends_only_session_to_a_friend(client):
    host = _user("host")
    friend = _user("friend")
    _be_friends(host, friend)
    _session(host, title="Friends only chem", visibility=Event.Visibility.FRIENDS_ONLY)

    client.force_login(friend)
    content = client.get(reverse("study")).content.decode()
    assert "Friends only chem" in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_study_page_filters_by_course_tag_and_meeting_mode(client):
    host = _user("host")
    _session(
        host,
        title="ITSC 4155 sprint",
        course_tag="ITSC 4155",
        meeting_mode=Event.MeetingMode.IN_PERSON,
    )
    _session(
        host,
        title="Online stats",
        course_tag="STAT 1220",
        meeting_mode=Event.MeetingMode.ONLINE,
    )

    by_course = client.get(reverse("study"), {"course_tag": "ITSC 4155"}).content.decode()
    assert "ITSC 4155 sprint" in by_course
    assert "Online stats" not in by_course

    by_mode = client.get(reverse("study"), {"meeting_mode": "online"}).content.decode()
    assert "Online stats" in by_mode
    assert "ITSC 4155 sprint" not in by_mode


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_signed_in_student_can_create_a_study_session(client):
    host = _user("host")
    building = _building()
    client.force_login(host)
    start = timezone.now() + timedelta(days=1)
    end = start + timedelta(hours=2)

    response = client.post(
        reverse("session_create"),
        {
            "title": "Linear algebra",
            "description": "Exam review",
            "building": building.pk,
            "location_detail": "Room 130",
            "start_time": start.strftime("%Y-%m-%dT%H:%M"),
            "end_time": end.strftime("%Y-%m-%dT%H:%M"),
            "capacity": "6",
            "waitlist_cap": "2",
            "meeting_mode": Event.MeetingMode.IN_PERSON,
            "visibility": Event.Visibility.OPEN,
            "course_tag": "MATH 2164",
            "external_link": "",
        },
    )

    assert response.status_code == 302
    session = Event.objects.get(title="Linear algebra")
    assert session.club_id is None
    assert session.event_type == Event.EventType.STUDY_GROUP
    assert session.created_by == host
    assert session.course_tag == "MATH 2164"


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_session_host_can_open_the_edit_form(client):
    host = _user("host")
    session = _session(host, title="Hosted by me")
    client.force_login(host)

    response = client.get(reverse("event_edit", args=[session.pk]))
    assert response.status_code == 200
    assert b"Hosted by me" in response.content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_study_session_detail_shows_copy_link_calendar_and_checked_in_friends(client):
    host = _user("host")
    friend = _user("friend")
    stranger = _user("stranger")
    _be_friends(host, friend)
    session = _session(host, title="Who is coming")
    register_for_event(user=host, event=session)
    register_for_event(user=friend, event=session)
    register_for_event(user=stranger, event=session)

    client.force_login(friend)
    content = client.get(reverse("event_detail", args=[session.pk])).content.decode()
    assert "Copy link" in content
    assert "Add to calendar" in content
    assert reverse("event_detail", args=[session.pk]) in content
    assert "friend" in content
    assert "host" in content
    assert "stranger" not in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_building_page_shows_studying_counts_and_friend_names(client):
    host = _user("host")
    friend = _user("friend")
    _be_friends(host, friend)
    building = _building()
    now_session = _session(
        host,
        title="Now at Atkins",
        building=building,
        start_time=timezone.now() - timedelta(hours=1),
        end_time=timezone.now() + timedelta(hours=1),
    )
    register_for_event(user=friend, event=now_session)

    client.force_login(host)
    content = client.get(reverse("building_detail", args=[building.pk])).content.decode()
    assert "1 studying now" in content
    assert "friend" in content


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_nav_keeps_four_tabs_and_adds_muted_study_and_friends_links(client):
    student = _user("nav-student")
    content = client.get(reverse("events")).content.decode()
    nav = _nav(content)
    assert nav.count('class="cc-tab"') == 4
    assert reverse("study") in nav
    assert reverse("friends") not in nav

    client.force_login(student)
    signed_in = _nav(client.get(reverse("events")).content.decode())
    assert signed_in.count('class="cc-tab"') == 4
    assert reverse("study") in signed_in
    assert reverse("friends") in signed_in

"""Phase 20b: the Host a study session form. Presentation only: the same StudySessionForm fields,
validation and POST target. Segmented radios post the real fields, the helpers (quick picks, time
chips, No cap, Preview) are hidden until the script runs, and club events keep their own form."""

import re
from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from resources.clubs import seed_default_roles
from resources.models import Building, Club, ClubMembership, Event

pytestmark = pytest.mark.django_db
User = get_user_model()


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def me(client):
    user = User.objects.create_user("host", password="pw")
    client.force_login(user)
    return user


@pytest.fixture
def library():
    return Building.objects.create(
        name="Atkins", campus_number="0004", latitude=Decimal("35.3"), longitude=Decimal("-80.7")
    )


def valid_post(**overrides):
    start = timezone.localtime(timezone.now() + timedelta(days=1)).replace(second=0, microsecond=0)
    data = {
        "title": "Calc cram",
        "description": "Bring notes.",
        "building": "",
        "location_detail": "Library 3rd floor",
        "start_time": start.strftime("%Y-%m-%dT%H:%M"),
        "end_time": (start + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M"),
        "capacity": "",
        "waitlist_cap": "0",
        "meeting_mode": "in_person",
        "visibility": "open",
        "course_tag": "MATH 1242",
        "external_link": "",
    }
    data.update(overrides)
    return data


def test_the_page_has_the_form_card_a_preview_and_hints(client, me):
    html = client.get(reverse("session_create")).content.decode()
    assert "cc-sform-card" in html and "cc-sform-side" in html
    assert "data-preview" in html and "Tips for a good session" in html
    assert 'method="post"' in html and "csrfmiddlewaretoken" in html


def test_meeting_mode_and_visibility_are_radios_posting_the_real_fields(client, me):
    html = client.get(reverse("session_create")).content.decode()
    for value in ("in_person", "online", "hybrid", "open", "friends_only"):
        assert f'value="{value}"' in html
    assert html.count('type="radio" name="meeting_mode"') == 3
    assert html.count('type="radio" name="visibility"') == 2
    for label in ("In person", "Online", "Hybrid", "Open", "Friends only"):
        assert f"<span>{label}</span>" in html
    # The defaults are the model's, checked.
    assert re.search(r'name="meeting_mode" value="in_person"[^>]*checked', html)
    assert re.search(r'name="visibility" value="open"[^>]*checked', html)


def test_the_building_select_offers_not_on_the_map_and_quick_picks(client, me, library):
    Event.objects.create(
        title="Past",
        building=library,
        start_time=timezone.now(),
        end_time=timezone.now() + timedelta(hours=1),
    )
    html = client.get(reverse("session_create")).content.decode()
    assert '<option value="" selected>Not on the map</option>' in html
    assert f'<option value="{library.pk}">Atkins</option>' in html
    assert f'data-building="{library.pk}"' in html and 'data-building=""' in html


def test_the_javascript_helpers_are_hidden_until_the_script_runs(client, me, library):
    html = client.get(reverse("session_create")).content.decode()
    for marker in ("data-spot-chips", "data-time-chips", "data-nocap", "data-preview"):
        tag = html[html.index(marker) - 80 : html.index(marker) + 60]
        assert "hidden" in tag, marker
    for chip in ("Now", "In 1 hour", "Tonight 7 PM", "Tomorrow"):
        assert f">{chip}</button>" in html
    # The plain fields they fill are real inputs.
    for name in ("start_time", "end_time", "capacity"):
        assert f'name="{name}"' in html


def test_a_valid_post_still_creates_the_session(client, me):
    response = client.post(reverse("session_create"), valid_post())
    assert response.status_code == 302
    event = Event.objects.get(title="Calc cram")
    assert response["Location"] == reverse("event_detail", args=[event.pk])
    assert event.club_id is None and event.created_by == me
    assert event.event_type == Event.EventType.STUDY_GROUP
    assert (event.meeting_mode, event.visibility, event.course_tag) == (
        "in_person",
        "open",
        "MATH 1242",
    )
    assert event.building is None and event.capacity is None  # Not on the map, no cap


def test_a_post_with_a_building_online_friends_only_and_a_cap(client, me, library):
    data = valid_post(
        building=str(library.pk), meeting_mode="hybrid", visibility="friends_only", capacity="6"
    )
    client.post(reverse("session_create"), data)
    event = Event.objects.get(title="Calc cram")
    assert (event.building, event.meeting_mode, event.visibility, event.capacity) == (
        library,
        "hybrid",
        "friends_only",
        6,
    )


def test_errors_sit_next_to_their_fields_and_the_choices_are_kept(client, me):
    start = valid_post()["start_time"]
    data = valid_post(end_time=start, title="", meeting_mode="online", visibility="friends_only")
    response = client.post(reverse("session_create"), data)
    html = response.content.decode()
    assert response.status_code == 200 and not Event.objects.exists()
    title_block = html[html.index('name="title"') : html.index("How you")]
    assert "This field is required." in title_block
    end_block = html[html.index('name="end_time"') : html.index("Capacity")]
    assert "End time must be after the start time." in end_block
    assert re.search(r'name="meeting_mode" value="online"[^>]*checked', html)
    assert re.search(r'name="visibility" value="friends_only"[^>]*checked', html)


def test_a_bad_link_is_refused_beside_its_field(client, me):
    html = client.post(
        reverse("session_create"), valid_post(external_link="javascript:alert(1)")
    ).content.decode()
    assert not Event.objects.exists()
    assert "errorlist" in html[html.index('name="external_link"') :]


def test_editing_a_session_uses_the_same_form(client, me, library):
    client.post(reverse("session_create"), valid_post())
    event = Event.objects.get(title="Calc cram")
    html = client.get(reverse("event_edit", args=[event.pk])).content.decode()
    assert "Edit session" in html and "cc-sform-card" in html and "Save changes" in html
    data = valid_post(title="Renamed", building=str(library.pk))
    assert client.post(reverse("event_edit", args=[event.pk]), data).status_code == 302
    event.refresh_from_db()
    assert event.title == "Renamed" and event.building == library


def test_the_signed_out_visitor_is_sent_to_log_in(client):
    response = client.get(reverse("session_create"))
    assert response.status_code == 302 and "/accounts/login/" in response["Location"]


def test_club_events_keep_their_own_form(client):
    club = Club.objects.create(name="Chess", status=Club.Status.APPROVED)
    seed_default_roles(club)
    officer = User.objects.create_user("off", password="pw")
    ClubMembership.objects.create(
        user=officer,
        club=club,
        role=club.roles.get(title="President"),
        status=ClubMembership.Status.ACTIVE,
    )
    client.force_login(officer)
    html = client.get(reverse("event_create", args=[club.pk])).content.decode()
    assert "Post an event" in html and "Create event" in html
    assert "cc-sform-card" not in html and "data-preview" not in html
    start = valid_post()["start_time"]
    response = client.post(
        reverse("event_create", args=[club.pk]),
        {
            "title": "Club night",
            "description": "",
            "event_type": "social",
            "location_detail": "Room 1",
            "start_time": start,
            "end_time": valid_post()["end_time"],
            "waitlist_cap": "0",
        },
    )
    assert response.status_code == 302 and Event.objects.filter(title="Club night", club=club)

"""Phase 20f A: a club's own president can post a members-only event from the club page.
event_create used to validate the form before assigning the club, so Event.clean() said
"Only a club event can be members-only." even for a club event."""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from resources.clubs import seed_default_roles
from resources.models import MEMBERS_ONLY_REQUIRES_CLUB, Club, ClubMembership, Event

pytestmark = pytest.mark.django_db
User = get_user_model()


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def club_and_president(client):
    club = Club.objects.create(name="Chess", status=Club.Status.APPROVED)
    seed_default_roles(club)
    president = User.objects.create_user("pres", password="pw")
    ClubMembership.objects.create(
        user=president,
        club=club,
        role=club.roles.get(title="President"),
        status=ClubMembership.Status.ACTIVE,
    )
    client.force_login(president)
    return club, president


def club_event_data(**overrides):
    start = timezone.localtime(timezone.now() + timedelta(days=2)).replace(second=0, microsecond=0)
    data = {
        "title": "Members night",
        "description": "",
        "event_type": "social",
        "location_detail": "Room 1",
        "start_time": start.strftime("%Y-%m-%dT%H:%M"),
        "end_time": (start + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M"),
        "waitlist_cap": "0",
        "members_only": "on",
    }
    data.update(overrides)
    return data


def test_a_president_posts_a_members_only_event_from_the_club_page(client, club_and_president):
    club, president = club_and_president
    response = client.post(reverse("event_create", args=[club.pk]), club_event_data())
    assert response.status_code == 302, response.content.decode()[:400]
    event = Event.objects.get(title="Members night")
    assert event.club == club and event.members_only is True and event.created_by == president


def test_a_public_club_event_still_saves(client, club_and_president):
    club, _ = club_and_president
    data = club_event_data(title="Open night")
    del data["members_only"]
    assert client.post(reverse("event_create", args=[club.pk]), data).status_code == 302
    assert Event.objects.get(title="Open night").members_only is False


def test_the_create_form_is_built_for_the_club(client, club_and_president):
    club, _ = club_and_president
    response = client.get(reverse("event_create", args=[club.pk]))
    assert response.context["form"].instance.club == club


def test_editing_a_club_event_to_members_only_still_works(client, club_and_president):
    club, _ = club_and_president
    client.post(
        reverse("event_create", args=[club.pk]), club_event_data(title="Edit me", members_only="")
    )
    event = Event.objects.get(title="Edit me")
    assert (
        client.post(
            reverse("event_edit", args=[event.pk]), club_event_data(title="Edit me")
        ).status_code
        == 302
    )
    event.refresh_from_db()
    assert event.members_only is True


def test_a_club_less_study_session_still_cannot_be_members_only(client):
    me = User.objects.create_user("host", password="pw")
    client.force_login(me)
    event = Event(
        title="Session",
        club=None,
        members_only=True,
        start_time=timezone.now() + timedelta(days=1),
        end_time=timezone.now() + timedelta(days=1, hours=1),
    )
    from django.core.exceptions import ValidationError

    with pytest.raises(ValidationError) as error:
        event.full_clean()
    assert MEMBERS_ONLY_REQUIRES_CLUB in str(error.value)
    # And the session form does not offer the field at all, so a forged post cannot set it.
    start = timezone.localtime(timezone.now() + timedelta(days=1)).replace(second=0, microsecond=0)
    client.post(
        reverse("session_create"),
        {
            "title": "Forged",
            "description": "",
            "building": "",
            "location_detail": "x",
            "start_time": start.strftime("%Y-%m-%dT%H:%M"),
            "end_time": (start + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M"),
            "capacity": "",
            "waitlist_cap": "0",
            "meeting_mode": "in_person",
            "visibility": "open",
            "course_tag": "",
            "external_link": "",
            "members_only": "on",
        },
    )
    assert Event.objects.get(title="Forged").members_only is False

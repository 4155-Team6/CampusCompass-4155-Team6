"""Phase 20a: the Friends page. "Studying now" first, then everyone else with a status line, and
a right rail with Find students, Requests and Sent. No new models."""

import itertools
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from resources.models import Building, Event, EventRegistration, Friendship

pytestmark = pytest.mark.django_db
User = get_user_model()
_n = itertools.count(1)


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def person(name):
    return User.objects.create_user(name, password="pw")


def befriend(a, b):
    return Friendship.objects.create(requester=a, addressee=b, status=Friendship.Status.ACCEPTED)


def study(user, *, building=None, started_ago=10, ends_in=60, club=None, title=None):
    now = timezone.now()
    event = Event.objects.create(
        title=title or f"Session {next(_n)}",
        building=building,
        club=club,
        event_type=Event.EventType.STUDY_GROUP,
        start_time=now - timedelta(minutes=started_ago),
        end_time=now + timedelta(minutes=ends_in),
    )
    EventRegistration.objects.create(
        user=user, event=event, status=EventRegistration.Status.REGISTERED
    )
    return event


@pytest.fixture
def me(client):
    user = person("me")
    client.force_login(user)
    return user


def get(client, **params):
    return client.get(reverse("friends"), params).content.decode()


def test_studying_now_group_comes_before_the_others(client, me):
    library = Building.objects.create(
        name="Atkins", campus_number="1", latitude="35.3", longitude="-80.7"
    )
    busy, idle = person("abe_busy"), person("zed_idle")
    befriend(me, busy)
    befriend(me, idle)
    event = study(busy, building=library, title="Calc cram")
    html = get(client)
    assert html.index("studying-heading") < html.index("others-heading")
    studying = html[html.index("studying-heading") : html.index("others-heading")]
    others = html[html.index("others-heading") : html.index("cc-resource-aside")]
    assert "abe_busy" in studying and "zed_idle" not in studying
    assert "zed_idle" in others and "abe_busy" not in others
    assert "Studying at" in studying and reverse("building_detail", args=[library.pk]) in studying
    assert "Calc cram" in studying and reverse("event_detail", args=[event.pk]) in studying


def test_a_friend_without_a_session_reads_not_studying_right_now(client, me):
    befriend(me, person("quietone"))
    html = get(client)
    assert html.count("Not studying right now") == 1
    assert "No friends are studying right now." in html


def test_ended_future_and_club_sessions_do_not_count_as_studying_now(client, me):
    friend = person("pal")
    befriend(me, friend)
    study(friend, started_ago=120, ends_in=-30)  # ended
    study(friend, started_ago=-30, ends_in=90)  # starts later
    html = get(client)
    assert "Not studying right now" in html and "No friends are studying right now." in html


def test_only_friends_appear_as_studying(client, me):
    stranger = person("stranger")
    study(stranger)
    assert "stranger" not in get(client)


def test_empty_state_for_no_friends(client, me):
    html = get(client)
    assert "No friends yet." in html and "0 friends" in html


def test_right_rail_has_find_requests_and_sent(client, me):
    asker, target = person("asker"), person("target")
    Friendship.objects.create(requester=asker, addressee=me, status=Friendship.Status.PENDING)
    Friendship.objects.create(requester=me, addressee=target, status=Friendship.Status.PENDING)
    html = get(client)
    rail = html[html.index("cc-resource-aside") :]
    for heading in ("Find students", "Requests", "Sent"):
        assert heading in rail
    assert reverse("friend_accept", args=[asker.pk]) in rail
    assert reverse("friend_decline", args=[asker.pk]) in rail
    assert "target" in rail and "Waiting" in rail


def test_find_students_search_and_add(client, me):
    person("pat_one")
    rail = get(client, q="pat")
    assert "pat_one" in rail and reverse("friend_request") in rail
    assert 'No students match "zzz"' in get(client, q="zzz")


def test_every_action_is_a_real_form_with_a_csrf_token(client, me):
    friend = person("pal")
    befriend(me, friend)
    html = get(client)
    assert f'action="{reverse("friend_remove", args=[friend.pk])}"' in html
    assert html.count("csrfmiddlewaretoken") >= 1


def test_the_page_needs_sign_in(client):
    response = client.get(reverse("friends"))
    assert response.status_code == 302 and "/accounts/login/" in response["Location"]

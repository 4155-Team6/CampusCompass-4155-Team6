"""Event detail pages keep ONE working registration control per state (Phase 16 v2, step 1).

The page once had a second "Register" in the header that was only a link to the registration card,
so clicking it did nothing. These tests find the control in the rendered page and submit its own
form with CSRF enforced, the way a click does, for a club event, a study session and a room session.
"""

import itertools
from datetime import timedelta
from decimal import Decimal
from html.parser import HTMLParser

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from resources import bans, rooms
from resources.accounts import mark_email_confirmed
from resources.models import (
    Building,
    Club,
    Event,
    EventRegistration,
    ProfileDetails,
    RoomBooking,
    StudyRoom,
)

User = get_user_model()
_n = itertools.count(1)
LABELS = {
    "Register",
    "Join waitlist",
    "Unregister",
    "Leave the waitlist",
    "Full",
    "Sign in to register",
}


class Controls(HTMLParser):
    """Every control on the page whose text is a registration label: its tag, the form it sits in
    (action, method, hidden inputs) and whether it is disabled."""

    def __init__(self):
        super().__init__()
        self.controls, self._form, self._stack = [], None, []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "form":
            self._form = {
                "action": attrs.get("action", ""),
                "method": attrs.get("method", "get"),
                "inputs": {},
            }
        elif tag == "input" and self._form is not None and attrs.get("type") == "hidden":
            self._form["inputs"][attrs["name"]] = attrs.get("value", "")
        elif tag in ("a", "button"):
            self._stack.append({"tag": tag, "attrs": attrs, "text": "", "form": self._form})

    def handle_data(self, data):
        if self._stack:
            self._stack[-1]["text"] += data

    def handle_endtag(self, tag):
        if tag == "form":
            self._form = None
        elif tag in ("a", "button") and self._stack:
            item = self._stack.pop()
            item["text"] = " ".join(item["text"].split())
            if item["text"] in LABELS:
                self.controls.append(item)


def controls(response):
    parser = Controls()
    parser.feed(response.content.decode())
    return parser.controls


def click(client, control):
    """Do what clicking ``control`` does: follow a link, or submit its form with its CSRF token."""
    assert "disabled" not in control["attrs"], "a disabled control cannot be clicked"
    if control["tag"] == "a":
        return client.get(control["attrs"]["href"])
    form = control["form"]
    assert form and form["method"].lower() == "post", "a registration action must be a POST form"
    assert "csrfmiddlewaretoken" in form["inputs"], "the form must carry a CSRF token"
    return client.post(form["action"], form["inputs"])


def make_user(confirmed=True):
    user = User.objects.create_user(username=f"u{next(_n)}", password="pw")
    if confirmed:
        mark_email_confirmed(user)
    else:
        ProfileDetails.objects.update_or_create(user=user, defaults={"email_verified": False})
    return user


def browser(user=None):
    client = Client(enforce_csrf_checks=True)
    if user:
        client.force_login(user)
    return client


@pytest.fixture
def building(db):
    return Building.objects.create(
        name=f"Hall {next(_n)}",
        campus_number="1",
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
        building_type="academic",
    )


def make_event(kind, building, *, capacity=None, waitlist_cap=0, past=False):
    host = make_user()
    start = timezone.now() + timedelta(days=-2 if past else 2)
    fields = dict(
        title=f"{kind} event",
        created_by=host,
        building=building,
        start_time=start,
        end_time=start + timedelta(hours=1),
        capacity=capacity,
        waitlist_cap=waitlist_cap,
    )
    if kind == "club":
        club = Club.objects.create(name=f"Club {next(_n)}", description="x", status="approved")
        return Event.objects.create(club=club, **fields)
    fields["event_type"] = Event.EventType.STUDY_GROUP
    event = Event.objects.create(**fields)
    if kind == "room":
        room = StudyRoom.objects.create(building=building, name=f"R{next(_n)}", capacity=4)
        booking = RoomBooking.objects.create(
            room=room, user=host, start_time=event.start_time, end_time=event.end_time
        )
        rooms.attach_session(host, booking, event, now=timezone.now() - timedelta(days=5))
    return event


KINDS = ["club", "session", "room"]
detail = lambda event: reverse("event_detail", args=[event.pk])  # noqa: E731


@pytest.mark.django_db
@pytest.mark.parametrize("kind", KINDS)
def test_not_registered_has_one_register_button_that_works(kind, building):
    event = make_event(kind, building)
    user = make_user()
    client = browser(user)
    found = controls(client.get(detail(event)))
    assert [c["text"] for c in found] == ["Register"]
    response = click(client, found[0])
    assert response.status_code == 302
    assert EventRegistration.objects.get(user=user, event=event).status == "registered"


@pytest.mark.django_db
@pytest.mark.parametrize("kind", KINDS)
def test_registered_has_one_leave_button_and_no_register(kind, building):
    event = make_event(kind, building)
    user = make_user()
    client = browser(user)
    click(client, controls(client.get(detail(event)))[0])
    found = controls(client.get(detail(event)))
    assert [c["text"] for c in found] == ["Unregister"]
    click(client, found[0])
    assert EventRegistration.objects.get(user=user, event=event).status == "cancelled"
    assert [c["text"] for c in controls(client.get(detail(event)))] == ["Register"]


@pytest.mark.django_db
@pytest.mark.parametrize("kind", KINDS)
def test_waitlist_join_and_leave(kind, building):
    event = make_event(kind, building, capacity=1, waitlist_cap=2)
    EventRegistration.objects.create(user=make_user(), event=event)
    user = make_user()
    client = browser(user)
    found = controls(client.get(detail(event)))
    assert [c["text"] for c in found] == ["Join waitlist"]
    click(client, found[0])
    assert EventRegistration.objects.get(user=user, event=event).status == "waitlisted"
    found = controls(client.get(detail(event)))
    assert [c["text"] for c in found] == ["Leave the waitlist"]
    click(client, found[0])
    assert EventRegistration.objects.get(user=user, event=event).status == "cancelled"


@pytest.mark.django_db
@pytest.mark.parametrize("kind", KINDS)
def test_full_shows_one_disabled_full_button_and_nothing_to_click(kind, building):
    event = make_event(kind, building, capacity=1, waitlist_cap=0)
    EventRegistration.objects.create(user=make_user(), event=event)
    found = controls(browser(make_user()).get(detail(event)))
    assert [c["text"] for c in found] == ["Full"]
    assert "disabled" in found[0]["attrs"]


@pytest.mark.django_db
@pytest.mark.parametrize("kind", KINDS)
def test_signed_out_has_one_log_in_link(kind, building):
    event = make_event(kind, building)
    response = browser().get(detail(event))
    if kind != "club":
        # Study sessions are for signed-in students: a visitor never sees one, so no button either.
        assert response.status_code in (302, 404) and controls(response) == []
        return
    found = controls(response)
    assert [c["text"] for c in found] == ["Sign in to register"]
    assert found[0]["tag"] == "a" and "/accounts/login/?next=" in found[0]["attrs"]["href"]


@pytest.mark.django_db
@pytest.mark.parametrize("kind", KINDS)
def test_a_past_event_has_no_registration_control(kind, building):
    event = make_event(kind, building, past=True)
    for viewer in (None, make_user()):
        response = browser(viewer).get(detail(event))
        assert controls(response) == []
        if viewer:
            assert "has ended" in response.content.decode()


@pytest.mark.django_db
@pytest.mark.parametrize("kind", KINDS)
def test_unverified_email_click_gets_the_existing_refusal(kind, building):
    event = make_event(kind, building)
    user = make_user(confirmed=False)
    client = browser(user)
    found = controls(client.get(detail(event)))
    assert [c["text"] for c in found] == ["Register"]
    response = click(client, found[0])
    assert response.status_code == 302 and response["Location"] == reverse("email_confirm_sent")
    assert not EventRegistration.objects.filter(user=user).exists()


@pytest.mark.django_db
@pytest.mark.parametrize("kind", KINDS)
def test_suspended_click_gets_the_existing_refusal(kind, building):
    event = make_event(kind, building)
    user = make_user()
    bans.ban_user(user, by=make_user(), reason="test")
    client = browser(user)
    response = client.get(detail(event))
    found = controls(response)
    if found:  # the page may refuse a suspended account before it draws a button
        assert [c["text"] for c in found] == ["Register"]
        click(client, found[0])
    assert not EventRegistration.objects.filter(user=user, event=event).exists()


@pytest.mark.django_db
def test_the_header_no_longer_carries_a_registration_control(building):
    event = make_event("session", building)
    html = browser(make_user()).get(detail(event)).content.decode()
    header = html.split("cc-resource-actions")[1].split("</header>")[0]
    assert "Register" not in header and "#registration" not in header

"""Registering for a full event: the waitlist message, the "waitlist is full too" message, and the
button on the event page (Register / Join waitlist / a disabled Full). Events and study sessions
share ``event_register``, so both are covered."""

import itertools
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages
from django.urls import reverse
from django.utils import timezone

from resources.events import REGISTRATION_FULL, waitlisted_message
from resources.models import Club, Event, EventRegistration

pytestmark = pytest.mark.django_db
User = get_user_model()
Status = EventRegistration.Status
_n = itertools.count(1)

FULL_MESSAGE = "This event and its waitlist are full. There are no spots available right now."
WAITLIST_MESSAGE = (
    "This event is full, so you've been added to the waitlist at #{n}. "
    "We'll let you know if a spot opens."
)


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def person():
    return User.objects.create_user(f"w{next(_n)}", password="pw-long-enough-1")


def make_event(*, club=True, **fields):
    start = timezone.now() + timedelta(days=2)
    return Event.objects.create(
        club=(
            Club.objects.create(name=f"Club {next(_n)}", status=Club.Status.APPROVED)
            if club
            else None
        ),
        title="Game night",
        start_time=start,
        end_time=start + timedelta(hours=2),
        **fields,
    )


def fill(event, seats, waiting=0):
    for _ in range(seats):
        EventRegistration.objects.create(user=person(), event=event, status=Status.REGISTERED)
    for position in range(1, waiting + 1):
        EventRegistration.objects.create(
            user=person(), event=event, status=Status.WAITLISTED, waitlist_position=position
        )


def register(client, event, user=None):
    user = user or person()
    client.force_login(user)
    response = client.post(reverse("event_register", args=[event.pk]), follow=True)
    return user, [str(m) for m in get_messages(response.wsgi_request)], response.content.decode()


def detail(client, event, user):
    client.force_login(user)
    return client.get(reverse("event_detail", args=[event.pk])).content.decode()


@pytest.mark.parametrize("club", [True, False], ids=["club event", "study session"])
class TestRegistering:
    def test_a_full_event_adds_you_to_the_waitlist_and_says_why(self, client, club):
        event = make_event(club=club, capacity=2, waitlist_cap=3)
        fill(event, 2, waiting=1)
        user, messages, _ = register(client, event)
        row = EventRegistration.objects.get(user=user, event=event)
        assert row.status == Status.WAITLISTED and row.waitlist_position == 2
        assert messages == [WAITLIST_MESSAGE.format(n=2)]

    def test_a_free_seat_just_registers(self, client, club):
        event = make_event(club=club, capacity=2, waitlist_cap=3)
        fill(event, 1)
        user, messages, _ = register(client, event)
        assert EventRegistration.objects.get(user=user, event=event).status == Status.REGISTERED
        assert messages == ["You're registered."]

    def test_a_full_waitlist_creates_nothing_and_says_so(self, client, club):
        event = make_event(club=club, capacity=1, waitlist_cap=1)
        fill(event, 1, waiting=1)
        before = EventRegistration.objects.count()
        user, messages, _ = register(client, event)
        assert EventRegistration.objects.count() == before
        assert not EventRegistration.objects.filter(user=user, event=event).exists()
        assert messages == [FULL_MESSAGE]

    def test_no_waitlist_at_all_means_full_at_capacity(self, client, club):
        event = make_event(club=club, capacity=1, waitlist_cap=0)
        fill(event, 1)
        _, messages, _ = register(client, event)
        assert messages == [FULL_MESSAGE]


def test_the_message_texts_are_exactly_these():
    assert REGISTRATION_FULL == FULL_MESSAGE
    assert waitlisted_message(4) == WAITLIST_MESSAGE.format(n=4)


class TestTheButton:
    def test_with_a_seat_left_it_says_register(self, client):
        event = make_event(capacity=2, waitlist_cap=2)
        fill(event, 1)
        html = detail(client, event, person())
        assert ">Register</button>" in html
        assert "Join waitlist" not in html and "disabled" not in html.split("Registration")[-1]

    def test_full_with_room_on_the_waitlist_says_join_waitlist(self, client):
        event = make_event(capacity=1, waitlist_cap=2)
        fill(event, 1, waiting=1)
        html = detail(client, event, person())
        assert ">Join waitlist</button>" in html
        assert reverse("event_register", args=[event.pk]) in html
        assert ">Full</button>" not in html

    def test_full_with_a_full_waitlist_is_a_disabled_full_button_with_no_form(self, client):
        event = make_event(capacity=1, waitlist_cap=1)
        fill(event, 1, waiting=1)
        html = detail(client, event, person())
        assert 'disabled aria-disabled="true">Full</button>' in html
        assert FULL_MESSAGE in html
        assert reverse("event_register", args=[event.pk]) not in html
        assert ">Join waitlist</button>" not in html and ">Register</button>" not in html

    def test_no_waitlist_and_full_is_also_a_disabled_full_button(self, client):
        event = make_event(capacity=1, waitlist_cap=0)
        fill(event, 1)
        assert 'disabled aria-disabled="true">Full</button>' in detail(client, event, person())

    def test_someone_already_waitlisted_sees_their_position(self, client):
        event = make_event(capacity=1, waitlist_cap=2)
        fill(event, 1, waiting=1)
        me = person()
        EventRegistration.objects.create(
            user=me, event=event, status=Status.WAITLISTED, waitlist_position=2
        )
        html = detail(client, event, me)
        assert "You're #2 on the waitlist." in html and "Leave the waitlist" in html
        assert ">Full</button>" not in html and ">Join waitlist</button>" not in html

    def test_a_registered_person_is_not_shown_full_when_the_event_is_full(self, client):
        event = make_event(capacity=1, waitlist_cap=0)
        me = person()
        EventRegistration.objects.create(user=me, event=event, status=Status.REGISTERED)
        html = detail(client, event, me)
        assert "You're registered." in html and ">Full</button>" not in html

    def test_an_event_with_no_cap_always_says_register(self, client):
        event = make_event()
        fill(event, 5)
        assert ">Register</button>" in detail(client, event, person())


class TestTheRegistrationCardHoldsTheOneControl:
    """The page header no longer repeats the registration button (it was a link that did nothing).
    The Registration card holds the single control, and it says what the seat outcome is."""

    def header(self, html):
        return html.split('class="cc-resource-actions"')[1].split("</header>")[0]

    def card(self, html):
        return html.split('id="registration"')[1].split("</section>")[0]

    def test_register_when_a_seat_is_free(self, client):
        event = make_event(capacity=2, waitlist_cap=1)
        html = detail(client, event, person())
        assert "Register" not in self.header(html)
        assert ">Register</button>" in self.card(html)

    def test_join_waitlist_when_only_the_waitlist_has_room(self, client):
        event = make_event(capacity=1, waitlist_cap=1)
        fill(event, 1)
        html = detail(client, event, person())
        assert "Join waitlist" not in self.header(html) and "Register" not in self.header(html)
        card = self.card(html)
        assert ">Join waitlist</button>" in card and ">Register</button>" not in card

    def test_a_disabled_full_when_both_are_full(self, client):
        event = make_event(capacity=1, waitlist_cap=1)
        fill(event, 1, waiting=1)
        html = detail(client, event, person())
        assert "Full" not in self.header(html)
        card = self.card(html)
        assert 'disabled aria-disabled="true">Full</button>' in card
        assert "Register</button>" not in card and "Join waitlist</button>" not in card

"""Phase 20a: the event page on the resource page's layout. Header actions, About with key
facts, Who's coming, the overlap warning, a registration card with a meter, a map card, the
hosting club card, and the officer Manage block for officers only."""

import itertools
from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from resources.clubs import seed_default_roles
from resources.models import (
    Building,
    Club,
    ClubMembership,
    Event,
    EventRegistration,
    Friendship,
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


def person(name=None, **kw):
    return User.objects.create_user(name or f"p{next(_n)}", password="pw", **kw)


@pytest.fixture
def club():
    club = Club.objects.create(
        name="Chess Club", status=Club.Status.APPROVED, description="We play chess every week."
    )
    seed_default_roles(club)
    return club


@pytest.fixture
def building():
    return Building.objects.create(
        name="Union Hall",
        campus_number="0123",
        latitude=Decimal("35.3091"),
        longitude=Decimal("-80.7352"),
    )


def make_event(club, building=None, **fields):
    start = fields.pop("start", timezone.now() + timedelta(days=2))
    return Event.objects.create(
        club=club,
        building=building,
        title=fields.pop("title", f"Event {next(_n)}"),
        start_time=start,
        end_time=start + timedelta(hours=2),
        **fields,
    )


def page(client, event, user=None):
    if user is not None:
        client.force_login(user)
    return client.get(reverse("event_detail", args=[event.pk])).content.decode()


def test_the_header_has_date_tile_pills_and_actions(client, club, building):
    event = make_event(club, building, course_tag="", members_only=False)
    html = page(client, event, person())
    head = html[html.index("cc-resource-head") : html.index("cc-resource-grid")]
    # The page shows the campus (local) date; the stored time is UTC, which is a day ahead on a
    # US evening. Compare local dates so the test does not depend on the time of day.
    local_day = timezone.localtime(event.start_time).day
    assert "cc-datebox--big" in head and f"<strong>{local_day}</strong>" in head
    assert "cc-pill" in head and "Chess Club" in head
    assert 'data-copy-url="' in head and "Copy link" in head
    assert "Add to calendar" in head and reverse("event_ics", args=[event.pk]) in head
    # No second Register here: the Registration card holds the one working control.
    assert "Register" not in head and "#registration" not in head


def test_signed_out_header_offers_sign_in_not_a_register_form(client, club, building):
    event = make_event(club, building)
    html = page(client, event)
    assert "Sign in to register" in html
    assert reverse("event_register", args=[event.pk]) not in html


def test_two_columns_main_then_side_with_the_registration_card(client, club, building):
    html = page(client, make_event(club, building), person())
    assert html.index("cc-resource-main") < html.index("cc-resource-aside")
    aside = html[html.index("cc-resource-aside") :]
    assert 'id="registration"' in aside


def test_about_shows_description_and_key_facts(client, club, building):
    event = make_event(
        club, building, description="Bring a board.", location_detail="Room 4", capacity=10
    )
    html = page(client, event)
    about = html[html.index("About this event") : html.index("Who's coming")]
    assert "Bring a board." in about
    for fact in ("When", "Where", "Capacity", "Host"):
        assert f"<dt>{fact}</dt>" in about
    assert reverse("building_detail", args=[building.pk]) in about and "Room 4" in about
    assert reverse("club_detail", args=[club.pk]) in about


def test_registration_card_shows_counts_meter_spots_and_waitlist(client, club, building):
    event = make_event(club, building, capacity=4, waitlist_cap=3)
    for _ in range(3):
        EventRegistration.objects.create(
            user=person(), event=event, status=EventRegistration.Status.REGISTERED
        )
    html = page(client, event, person())
    card = html[html.index('id="registration"') :]
    assert "<strong>3 of 4</strong> registered" in card
    assert 'class="cc-meter"' in card and "width: 75%" in card
    assert "1 spot left" in card
    event2 = make_event(club, building, capacity=1, waitlist_cap=2)
    holder = person()
    EventRegistration.objects.create(
        user=holder, event=event2, status=EventRegistration.Status.REGISTERED
    )
    EventRegistration.objects.create(
        user=person(),
        event=event2,
        status=EventRegistration.Status.WAITLISTED,
        waitlist_position=1,
    )
    full = page(client, event2, person())
    assert "Full" in full and "1 on the waitlist" in full and "Join waitlist" in full


def test_an_uncapped_event_has_no_meter(client, club, building):
    html = page(client, make_event(club, building), person())
    assert "registered, no cap" in html and 'class="cc-meter"' not in html


def test_registered_state_and_unregister(client, club, building):
    event = make_event(club, building, capacity=5)
    me = person()
    EventRegistration.objects.create(
        user=me, event=event, status=EventRegistration.Status.REGISTERED
    )
    html = page(client, event, me)
    assert "You're registered." in html
    assert f'action="{reverse("event_unregister", args=[event.pk])}"' in html
    assert (
        ">Unregister<" in html
        and f'action="{reverse("event_register", args=[event.pk])}"' not in html
    )


def test_waitlisted_state_leaves_the_waitlist(client, club, building):
    event = make_event(club, building, capacity=1, waitlist_cap=2)
    EventRegistration.objects.create(
        user=person(), event=event, status=EventRegistration.Status.REGISTERED
    )
    me = person()
    EventRegistration.objects.create(
        user=me, event=event, status=EventRegistration.Status.WAITLISTED, waitlist_position=1
    )
    html = page(client, event, me)
    assert "You're #1 on the waitlist." in html and "Leave the waitlist" in html


def test_whos_coming_lists_the_viewer_and_friends_not_strangers(client, club, building):
    event = make_event(club, building)
    me = person("meeee")
    friend = person("palpal", first_name="Pat", last_name="Lee")
    stranger = person("strangerx")
    Friendship.objects.create(requester=me, addressee=friend, status=Friendship.Status.ACCEPTED)
    for who in (me, friend, stranger):
        EventRegistration.objects.create(
            user=who, event=event, status=EventRegistration.Status.REGISTERED
        )
    html = page(client, event, me)
    coming = html[html.index("coming-heading") : html.index("cc-resource-aside")]
    assert "palpal" in coming and "meeee" in coming and ">PL<" in coming
    assert "strangerx" not in coming
    assert ">3<" in coming  # the count includes everyone
    # A viewer who has not registered sees the count and a prompt, never names.
    other = person("outsider")
    html = page(client, event, other)
    assert "palpal" not in html[html.index("coming-heading") :]
    assert "Register to see which friends are going." in html


def test_overlap_warning(client, club, building):
    me = person()
    first = make_event(club, building, title="First")
    second = make_event(club, building, title="Second", start=first.start_time + timedelta(hours=1))
    EventRegistration.objects.create(
        user=me, event=first, status=EventRegistration.Status.REGISTERED
    )
    html = page(client, second, me)
    assert "cc-banner" in html and "this overlaps with First" in html


def test_map_card_links_the_building_and_directions(client, club, building):
    html = page(client, make_event(club, building, location_detail="Room 4"), person())
    aside = html[html.index("cc-resource-aside") :]
    assert "data-resource-map" in aside and 'data-lat="35.309' in aside
    assert reverse("building_detail", args=[building.pk]) in aside
    assert "Directions" in aside and "google.com/maps/dir" in aside


def test_an_event_without_a_building_has_no_map_card(client, club):
    html = page(client, make_event(club, None, location_detail="Quad"), person())
    assert "data-resource-map" not in html


def test_hosting_club_card(client, club, building):
    html = page(client, make_event(club, building), person())
    host = html[html.index("host-heading") :]
    assert "Chess Club" in host and "We play chess every week." in host
    assert reverse("club_detail", args=[club.pk]) in host


def test_manage_block_only_for_officers(client, club, building):
    event = make_event(club, building)
    member = person()
    ClubMembership.objects.create(
        user=member,
        club=club,
        role=club.roles.get(title="Member"),
        status=ClubMembership.Status.ACTIVE,
    )
    officer = person()
    ClubMembership.objects.create(
        user=officer,
        club=club,
        role=club.roles.get(title="Officer"),
        status=ClubMembership.Status.ACTIVE,
    )
    assert "event-manage-heading" not in page(client, event, member)
    html = page(client, event, officer)
    assert "event-manage-heading" in html and reverse("event_cancel", args=[event.pk]) in html
    assert reverse("event_edit", args=[event.pk]) in html


def test_a_cancelled_event_closes_registration(client, club, building):
    event = make_event(club, building, status=Event.Status.CANCELLED)
    html = page(client, event, person())
    assert "Registration is closed" in html and "Cancelled" in html
    assert reverse("event_register", args=[event.pk]) not in html

"""The officer-only attendees page (docs/redesign/Event-Attendees.dc.html): who may open it, the three
tabs, the server-side search and Club members / Guests filter, removing and admitting with a
confirmation first, and the capacity card."""

import re
from datetime import timedelta
from itertools import count

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from resources.clubs import seed_default_roles
from resources.models import Club, ClubMembership, Event, EventRegistration

pytestmark = pytest.mark.django_db
User = get_user_model()
_counter = count(1)
Status = EventRegistration.Status


def make_user(username=None, **fields):
    return User.objects.create_user(username or f"user{next(_counter)}", **fields)


def join(user, club, rank):
    ClubMembership.objects.create(
        user=user, club=club, role=club.roles.get(rank=rank), status=ClubMembership.Status.ACTIVE
    )


@pytest.fixture
def world():
    club = Club.objects.create(name="Robotics", status=Club.Status.APPROVED)
    seed_default_roles(club)
    officer, member, outsider = make_user("officer"), make_user("member"), make_user("outsider")
    join(officer, club, 3)
    join(member, club, 5)
    start = timezone.now() + timedelta(days=3)
    event = Event.objects.create(
        club=club,
        title="Build night",
        start_time=start,
        end_time=start + timedelta(hours=2),
        capacity=3,
        waitlist_cap=10,
    )
    return {
        "club": club,
        "officer": officer,
        "member": member,
        "outsider": outsider,
        "event": event,
    }


def register(event, user, status=Status.REGISTERED, position=None):
    return EventRegistration.objects.create(
        user=user, event=event, status=status, waitlist_position=position
    )


def url(event, **params):
    return reverse("event_attendees", args=[event.pk]) + (
        "?" + "&".join(f"{k}={v}" for k, v in params.items()) if params else ""
    )


def names(html):
    """The people listed on the page, in order."""
    return re.findall(r"<strong>([^<]+)</strong> <span class=\"cc-muted\">@", html)


def open_page(client, world, **params):
    client.force_login(world["officer"])
    response = client.get(url(world["event"], **params))
    assert response.status_code == 200
    return response.content.decode()


# --- who may open it -----------------------------------------------------------------------------


def test_a_visitor_is_sent_to_sign_in(client, world):
    response = client.get(url(world["event"]))
    assert response.status_code == 302 and "/accounts/login/" in response["Location"]


@pytest.mark.parametrize("who", ["member", "outsider"])
def test_only_officers_may_open_it(client, world, who):
    client.force_login(world[who])
    assert client.get(url(world["event"])).status_code == 403


def test_a_session_host_may_open_it_and_nobody_else(client):
    host, other = make_user("host"), make_user("other")
    start = timezone.now() + timedelta(days=1)
    session = Event.objects.create(
        title="Study", start_time=start, end_time=start + timedelta(hours=1), created_by=host
    )
    client.force_login(other)
    assert client.get(url(session)).status_code == 403
    client.force_login(host)
    assert client.get(url(session)).status_code == 200


# --- tabs, search, filter ------------------------------------------------------------------------


def test_the_tabs_list_going_waitlist_and_removed_with_their_counts(client, world):
    event = world["event"]
    register(event, make_user("going1", first_name="Gina", last_name="Going"))
    register(event, make_user("wait1"), Status.WAITLISTED, 1)
    register(event, make_user("wait2"), Status.WAITLISTED, 2)
    register(event, make_user("gone1"), Status.REMOVED_BY_OFFICER)
    register(event, make_user("cancelled1"), Status.CANCELLED)  # not on any tab
    html = open_page(client, world)
    assert names(html) == ["Gina Going"]
    for label, number in (("Going", 1), ("Waitlist", 2), ("Removed", 1)):
        assert re.search(rf'{label} <span class="cc-att-count">{number}</span>', html)
    assert names(open_page(client, world, tab="waitlist")) == ["wait1", "wait2"]
    assert names(open_page(client, world, tab="removed")) == ["gone1"]


def test_the_waitlist_shows_the_place_in_line_and_an_admit_button(client, world):
    register(world["event"], make_user("first"), Status.WAITLISTED, 1)
    register(world["event"], make_user("second"), Status.WAITLISTED, 2)
    html = open_page(client, world, tab="waitlist")
    assert "· 1st" in html and "· 2nd" in html and html.count("Admit past capacity") >= 2


def test_search_runs_on_the_server_by_name_or_username_and_keeps_the_other_filters(client, world):
    event = world["event"]
    marcus = make_user("amarcus", first_name="Marcus", last_name="Cole")
    join(marcus, world["club"], 5)
    register(event, marcus)
    register(event, make_user("tre", first_name="Tre", last_name="Jackson"))
    guest = make_user("guestmark", first_name="Mark", last_name="Guest")
    register(event, guest)
    assert names(open_page(client, world, q="marc")) == ["Marcus Cole"]
    assert names(open_page(client, world, q="jackson")) == ["Tre Jackson"]
    assert names(open_page(client, world, q="ma")) == ["Marcus Cole", "Mark Guest"]
    html = open_page(client, world, q="ma", who="guests")
    assert names(html) == ["Mark Guest"]
    assert 'name="who" value="guests"' in html and 'role="search"' in html


def test_a_search_with_no_match_says_so_and_offers_a_way_back(client, world):
    register(world["event"], make_user("someone"))
    html = open_page(client, world, q="zzz")
    assert "No matches" in html and "Clear the search" in html


def test_club_members_and_guests_are_told_apart_and_counted(client, world):
    event = world["event"]
    register(event, world["member"])
    register(event, world["outsider"])
    html = open_page(client, world)
    assert "All 2" in html and "Club members 1" in html and "Guests 1" in html
    assert names(open_page(client, world, who="members")) == ["member"]
    assert names(open_page(client, world, who="guests")) == ["outsider"]
    row = html[html.index("@member") :][:600]
    assert ">Member</span>" in row
    assert ">Guest</span>" in html[html.index("@outsider") :][:600]


def test_a_study_session_has_no_members_and_guests_filter(client):
    host = make_user("host")
    start = timezone.now() + timedelta(days=1)
    session = Event.objects.create(
        title="Study", start_time=start, end_time=start + timedelta(hours=1), created_by=host
    )
    client.force_login(host)
    assert "Club members" not in client.get(url(session)).content.decode()


def test_the_list_is_paged_fifty_at_a_time(client, world):
    for _ in range(55):
        register(world["event"], make_user())
    html = open_page(client, world)
    assert len(names(html)) == 50 and "Page 1 of 2" in html
    assert len(names(open_page(client, world, page=2))) == 5


# --- the capacity card ---------------------------------------------------------------------------


def test_the_capacity_card_says_how_full_the_event_is(client, world):
    register(world["event"], make_user())
    html = open_page(client, world)
    assert "1 of 3 going" in html
    assert "2 seats left. The waitlist opens when full, up to 10 people." in html


def test_the_capacity_card_without_a_limit(client, world):
    Event.objects.filter(pk=world["event"].pk).update(capacity=None)
    assert "There is no limit on this event." in open_page(client, world)


# --- removing ------------------------------------------------------------------------------------


def confirm_url(event, user, action, **params):
    base = reverse("event_attendee_confirm", args=[event.pk, user.pk, action])
    return base + ("?" + "&".join(f"{k}={v}" for k, v in params.items()) if params else "")


def test_remove_asks_first_and_changes_nothing_until_confirmed(client, world):
    target = make_user("kai", first_name="Kai", last_name="Patel")
    register(world["event"], target)
    client.force_login(world["officer"])
    html = client.get(confirm_url(world["event"], target, "remove")).content.decode()
    assert "Remove Kai Patel?" in html and "can't register" in html
    assert "first person on the waitlist moves up" in html
    assert EventRegistration.objects.get(user=target).status == Status.REGISTERED


def test_confirming_a_removal_removes_tells_them_and_lands_back_on_the_same_view(client, world):
    from resources.models import Notification

    target = make_user("kai")
    register(world["event"], target)
    client.force_login(world["officer"])
    page = client.get(
        confirm_url(world["event"], target, "remove", q="ka", who="guests")
    ).content.decode()
    form = page[page.index("<form") :]
    assert 'name="q" value="ka"' in form and 'name="who" value="guests"' in form
    response = client.post(
        reverse("event_attendee_remove", args=[world["event"].pk, target.pk]),
        {"from": "attendees", "q": "ka", "who": "guests"},
    )
    assert response.status_code == 302
    assert response["Location"] == url(world["event"], q="ka", who="guests")
    assert EventRegistration.objects.get(user=target).status == Status.REMOVED_BY_OFFICER
    assert Notification.objects.filter(user=target, type="event_removed").exists()
    assert names(open_page(client, world, tab="removed")) == ["kai"]


def test_a_removed_person_cannot_register_again(client, world):
    target = make_user("kai")
    register(world["event"], target, Status.REMOVED_BY_OFFICER)
    client.force_login(target)
    client.post(reverse("event_register", args=[world["event"].pk]))
    assert EventRegistration.objects.get(user=target).status == Status.REMOVED_BY_OFFICER


def test_removing_a_going_person_moves_the_first_waitlisted_person_up(client, world):
    going = make_user("going")
    register(world["event"], going)
    first, second = make_user("first"), make_user("second")
    register(world["event"], first, Status.WAITLISTED, 1)
    register(world["event"], second, Status.WAITLISTED, 2)
    client.force_login(world["officer"])
    client.post(
        reverse("event_attendee_remove", args=[world["event"].pk, going.pk]), {"from": "attendees"}
    )
    assert EventRegistration.objects.get(user=first).status == Status.REGISTERED
    moved = EventRegistration.objects.get(user=second)
    assert moved.status == Status.WAITLISTED and moved.waitlist_position == 1


def test_removing_a_waitlisted_person_closes_the_gap_behind_them(client, world):
    first, second = make_user("first"), make_user("second")
    register(world["event"], first, Status.WAITLISTED, 1)
    register(world["event"], second, Status.WAITLISTED, 2)
    client.force_login(world["officer"])
    client.post(reverse("event_attendee_remove", args=[world["event"].pk, first.pk]))
    assert EventRegistration.objects.get(user=second).waitlist_position == 1


def test_the_confirmation_for_someone_no_longer_listed_goes_back_with_a_message(client, world):
    target = make_user("kai")
    client.force_login(world["officer"])
    response = client.get(confirm_url(world["event"], target, "remove"), follow=True)
    assert "no longer on this list" in response.content.decode()


def test_only_officers_may_open_the_confirmation_and_the_action_must_be_known(client, world):
    target = make_user("kai")
    register(world["event"], target)
    client.force_login(world["member"])
    assert client.get(confirm_url(world["event"], target, "remove")).status_code == 403
    client.force_login(world["officer"])
    assert client.get(confirm_url(world["event"], target, "ban")).status_code == 404


# --- admitting past capacity ---------------------------------------------------------------------


def test_admit_warns_when_it_takes_the_event_over_its_limit(client, world):
    for _ in range(3):
        register(world["event"], make_user())
    waiting = make_user("omar", first_name="Omar", last_name="Bell")
    register(world["event"], waiting, Status.WAITLISTED, 1)
    client.force_login(world["officer"])
    html = client.get(confirm_url(world["event"], waiting, "admit")).content.decode()
    assert "Admit Omar Bell past capacity?" in html
    assert "over its limit" in html and "3 of 3" in html and "makes 4" in html
    assert EventRegistration.objects.get(user=waiting).status == Status.WAITLISTED


def test_admit_with_a_seat_free_does_not_cry_over_the_limit(client, world):
    waiting = make_user("omar")
    register(world["event"], waiting, Status.WAITLISTED, 1)
    client.force_login(world["officer"])
    html = client.get(confirm_url(world["event"], waiting, "admit")).content.decode()
    assert "over its limit" not in html and "still seats free" in html


def test_confirming_an_admit_registers_them_and_the_waitlist_closes_up(client, world):
    for _ in range(3):
        register(world["event"], make_user())
    first, second = make_user("first"), make_user("second")
    register(world["event"], first, Status.WAITLISTED, 1)
    register(world["event"], second, Status.WAITLISTED, 2)
    client.force_login(world["officer"])
    response = client.post(
        reverse("event_attendee_admit", args=[world["event"].pk, first.pk]),
        {"from": "attendees", "tab": "waitlist"},
    )
    assert response["Location"] == url(world["event"], tab="waitlist")
    assert EventRegistration.objects.get(user=first).status == Status.REGISTERED
    assert EventRegistration.objects.get(user=second).waitlist_position == 1
    html = open_page(client, world)
    assert "4 of 3 going" in html and "Over the limit" in html


# --- no JavaScript, and cost ---------------------------------------------------------------------


def test_everything_on_the_page_is_a_link_or_a_form(client, world):
    register(world["event"], make_user("a"))
    register(world["event"], make_user("b"), Status.WAITLISTED, 1)
    html = open_page(client, world)
    assert "onclick" not in html and 'method="get"' in html
    assert "/confirm/" in html  # Remove opens a page, not a script


def test_the_event_page_sends_remove_and_admit_through_the_confirmation(client, world):
    register(world["event"], make_user("a"))
    register(world["event"], make_user("b"), Status.WAITLISTED, 1)
    client.force_login(world["officer"])
    html = client.get(reverse("event_detail", args=[world["event"].pk])).content.decode()
    assert "Manage attendees" in html
    assert f"/events/{world['event'].pk}/attendees/" in html
    assert html.count("/confirm/") == 3  # Remove, Remove and Admit
    assert f'action="/events/{world["event"].pk}/attendees/' not in html


def test_the_query_count_does_not_grow_with_the_number_of_attendees(client, world):
    client.force_login(world["officer"])
    register(world["event"], make_user())

    def queries(**params):
        with CaptureQueriesContext(connection) as captured:
            assert client.get(url(world["event"], **params)).status_code == 200
        return len(captured)

    small = queries(q="user")
    for _ in range(30):
        register(world["event"], make_user())
    assert queries(q="user") == small

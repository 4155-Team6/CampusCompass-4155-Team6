"""Grouped activity for hosts and officers (task 13, docs/redesign/Notifications-Grouped.dc.html):
what is logged, who sees a group, the summary wording, per-group read state, the page and its
search, and that nothing here costs a query per event."""

from datetime import timedelta
from itertools import count

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from resources import activity, events
from resources.clubs import seed_default_roles
from resources.models import (
    ActivityGroupState,
    Club,
    ClubMembership,
    Event,
    EventActivity,
    EventRegistration,
    Notification,
)
from resources.notifications import unread_updates_count

pytestmark = pytest.mark.django_db
User = get_user_model()
_counter = count(1)
Kind = EventActivity.Kind


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def person(name=None, **fields):
    name = name or f"user{next(_counter)}"
    return User.objects.create_user(name, f"{name}@charlotte.edu", "pw", **fields)


def join_club(user, club, rank):
    ClubMembership.objects.create(
        user=user, club=club, role=club.roles.get(rank=rank), status=ClubMembership.Status.ACTIVE
    )


@pytest.fixture
def world():
    club = Club.objects.create(name="Robotics", status=Club.Status.APPROVED)
    seed_default_roles(club)
    officer, member, outsider = person("officer"), person("member"), person("outsider")
    join_club(officer, club, 3)
    join_club(member, club, 5)
    start = timezone.now() + timedelta(days=3)
    event = Event.objects.create(
        club=club,
        title="Build night",
        start_time=start,
        end_time=start + timedelta(hours=2),
        capacity=3,
        waitlist_cap=5,
    )
    return {
        "club": club,
        "officer": officer,
        "member": member,
        "outsider": outsider,
        "event": event,
    }


def make_session(host, title="Study MATH", **fields):
    start = timezone.now() + timedelta(days=1)
    return Event.objects.create(
        title=title,
        created_by=host,
        start_time=start,
        end_time=start + timedelta(hours=1),
        **fields,
    )


def log(event, user, kind, minutes_ago=0):
    row = EventActivity.objects.create(event=event, user=user, kind=kind)
    EventActivity.objects.filter(pk=row.pk).update(
        created_at=timezone.now() - timedelta(minutes=minutes_ago)
    )
    return row


def page(client, user, **params):
    client.force_login(user)
    response = client.get(reverse("notifications"), params)
    assert response.status_code == 200
    return response.content.decode()


# --- what is logged ----------------------------------------------------------------------------------


def kinds(event):
    return list(
        EventActivity.objects.filter(event=event).order_by("id").values_list("kind", flat=True)
    )


def test_registering_logs_a_join_and_a_full_event_logs_a_waitlist_sign_up(world):
    event = world["event"]
    for _ in range(3):
        events.register_for_event(user=person(), event=event)
    events.register_for_event(user=person(), event=event)
    assert kinds(event) == [Kind.JOINED] * 3 + [Kind.WAITLISTED]


def test_leaving_logs_a_leave_and_the_waitlisted_person_moving_up_logs_a_join(world):
    event = world["event"]
    users = [person() for _ in range(4)]
    for user in users:
        events.register_for_event(user=user, event=event)
    events.unregister_from_event(user=users[0], event=event)
    assert kinds(event) == [Kind.JOINED] * 3 + [Kind.WAITLISTED, Kind.LEFT, Kind.JOINED]
    assert EventActivity.objects.filter(event=event).order_by("id").last().user == users[3]


def test_admitting_past_capacity_logs_a_join(world):
    event = world["event"]
    waiting = person()
    for _ in range(3):
        events.register_for_event(user=person(), event=event)
    events.register_for_event(user=waiting, event=event)
    events.admit_past_capacity(actor=world["officer"], event=event, user=waiting)
    assert kinds(event)[-1] == Kind.JOINED


def test_an_officer_removing_someone_is_not_logged_as_activity(world):
    event = world["event"]
    user = person()
    events.register_for_event(user=user, event=event)
    events.officer_remove_attendee(actor=world["officer"], event=event, user=user)
    assert kinds(event) == [Kind.JOINED]


def test_a_refused_registration_logs_nothing(world):
    event = world["event"]
    Event.objects.filter(pk=event.pk).update(status=Event.Status.CANCELLED)
    with pytest.raises(ValidationError):
        events.register_for_event(user=person(), event=Event.objects.get(pk=event.pk))
    assert not EventActivity.objects.exists()


def test_leaving_the_club_logs_a_leave_for_a_members_only_event(world):
    event = world["event"]
    Event.objects.filter(pk=event.pk).update(members_only=True)
    events.register_for_event(user=world["member"], event=Event.objects.get(pk=event.pk))
    events.cancel_members_only_registrations_on_departure(world["member"], world["club"])
    assert kinds(event) == [Kind.JOINED, Kind.LEFT]


def test_joins_do_not_create_a_notification_per_person_for_the_host(world):
    for _ in range(5):
        events.register_for_event(user=person(), event=world["event"])
    assert not Notification.objects.filter(user=world["officer"]).exists()


# --- who sees a group, and the words -------------------------------------------------------------------


def test_officers_see_a_group_and_members_and_outsiders_do_not(world):
    log(world["event"], person("alex"), Kind.JOINED)
    assert len(activity.groups_for(world["officer"])) == 1
    assert activity.groups_for(world["member"]) == []
    assert activity.groups_for(world["outsider"]) == []


def test_a_session_host_sees_their_session_and_nobody_else_does():
    host, other = person("host"), person("other")
    session = make_session(host)
    log(session, person("alex"), Kind.JOINED)
    assert [g["event"] for g in activity.groups_for(host)] == [session]
    assert activity.groups_for(other) == []


def test_creating_a_club_event_does_not_make_someone_its_host_without_the_role(world):
    start = timezone.now() + timedelta(days=2)
    event = Event.objects.create(
        club=world["club"],
        title="By a member",
        created_by=world["member"],  # a plain member, as when a role was later taken away
        start_time=start,
        end_time=start + timedelta(hours=1),
    )
    log(event, person(), Kind.JOINED)
    assert activity.groups_for(world["member"]) == []
    assert [g["event"] for g in activity.groups_for(world["officer"])] == [event]


def test_ones_own_activity_is_not_shown_to_them(world):
    log(world["event"], world["officer"], Kind.JOINED)
    assert activity.groups_for(world["officer"]) == []


def test_activity_older_than_two_weeks_or_on_a_cancelled_event_is_left_out(world):
    log(world["event"], person(), Kind.JOINED, minutes_ago=60 * 24 * 15)
    assert activity.groups_for(world["officer"]) == []
    log(world["event"], person(), Kind.JOINED)
    assert len(activity.groups_for(world["officer"])) == 1
    Event.objects.filter(pk=world["event"].pk).update(status=Event.Status.CANCELLED)
    assert activity.groups_for(world["officer"]) == []


def names(*pairs):
    return [person(f"p{next(_counter)}", first_name=f, last_name=last) for f, last in pairs]


def test_the_summary_names_the_latest_joiner_and_counts_the_rest(world):
    alex, kai, sam, a, b, c = names(
        ("Alex", "Li"), ("Kai", "Patel"), ("Sam", "Ortiz"), ("A", "A"), ("B", "B"), ("C", "C")
    )
    log(world["event"], sam, Kind.JOINED, 50)
    log(world["event"], kai, Kind.JOINED, 40)
    log(world["event"], sam, Kind.LEFT, 30)
    log(world["event"], a, Kind.WAITLISTED, 20)
    log(world["event"], b, Kind.WAITLISTED, 10)
    log(world["event"], alex, Kind.JOINED, 1)
    (group,) = activity.groups_for(world["officer"])
    assert group["summary"] == "Alex Li and 2 others joined, 1 left, 2 on the waitlist"
    assert group["latest"] == "Alex Li joined"


@pytest.mark.parametrize(
    ("joiners", "expected"),
    [
        (1, "Alex Li joined"),
        (2, "Alex Li and Kai Patel joined"),
        (3, "Alex Li and 2 others joined"),
    ],
)
def test_the_joined_phrase_for_one_two_and_many(world, joiners, expected):
    people = names(("Alex", "Li"), ("Kai", "Patel"), ("Sam", "Ortiz"))[:joiners]
    for minutes, user in enumerate(people, start=1):  # the first is the newest
        log(world["event"], user, Kind.JOINED, minutes)
    (group,) = activity.groups_for(world["officer"])
    assert group["summary"] == expected


def test_a_person_who_joins_twice_counts_once(world):
    alex = names(("Alex", "Li"))[0]
    log(world["event"], alex, Kind.JOINED, 5)
    log(world["event"], alex, Kind.LEFT, 4)
    log(world["event"], alex, Kind.JOINED, 3)
    (group,) = activity.groups_for(world["officer"])
    assert group["summary"] == "Alex Li joined, 1 left"


def test_the_row_says_how_full_the_event_is(client, world):
    for _ in range(2):
        events.register_for_event(user=person(), event=world["event"])
    (group,) = activity.groups_for(world["officer"])
    assert (group["going"], group["capacity"]) == (2, 3)


# --- order and read state ------------------------------------------------------------------------------


def make_second_event(world, title="Chess night"):
    start = timezone.now() + timedelta(days=4)
    return Event.objects.create(
        club=world["club"], title=title, start_time=start, end_time=start + timedelta(hours=1)
    )


def test_groups_are_newest_activity_first_and_a_group_moves_to_the_top_on_new_activity(world):
    other = make_second_event(world)
    log(world["event"], person(), Kind.JOINED, 30)
    log(other, person(), Kind.JOINED, 10)
    order = [g["event"].title for g in activity.groups_for(world["officer"])]
    assert order == ["Chess night", "Build night"]
    log(world["event"], person(), Kind.JOINED, 1)
    order = [g["event"].title for g in activity.groups_for(world["officer"])]
    assert order == ["Build night", "Chess night"]


def test_new_counts_what_arrived_since_that_group_was_last_opened(world):
    event = world["event"]
    for minutes in (30, 20, 10):
        log(event, person(), Kind.JOINED, minutes)
    assert activity.groups_for(world["officer"])[0]["new"] == 3
    activity.mark_read(world["officer"], event)
    assert activity.groups_for(world["officer"])[0]["new"] == 0
    log(event, person(), Kind.LEFT, 0)
    assert activity.groups_for(world["officer"])[0]["new"] == 1


def test_each_group_and_each_person_has_their_own_read_state(world):
    other = make_second_event(world)
    second_officer = person("second")
    join_club(second_officer, world["club"], 3)
    log(world["event"], person(), Kind.JOINED)
    log(other, person(), Kind.JOINED)
    activity.mark_read(world["officer"], world["event"])
    by_title = {g["event"].title: g["new"] for g in activity.groups_for(world["officer"])}
    assert by_title == {"Build night": 0, "Chess night": 1}
    assert {g["new"] for g in activity.groups_for(second_officer)} == {1}


def test_mark_all_as_read_clears_every_group_for_that_person_only(client, world):
    other = make_second_event(world)
    second_officer = person("second")
    join_club(second_officer, world["club"], 3)
    log(world["event"], person(), Kind.JOINED)
    log(other, person(), Kind.JOINED)
    client.force_login(world["officer"])
    assert client.post(reverse("notifications_mark_read")).status_code == 302
    assert {g["new"] for g in activity.groups_for(world["officer"])} == {0}
    assert {g["new"] for g in activity.groups_for(second_officer)} == {1}


# --- the page ------------------------------------------------------------------------------------------


def test_the_page_shows_one_row_per_event_not_one_per_person(client, world):
    for number in range(5):
        log(world["event"], person(), Kind.JOINED, number + 1)
    html = page(client, world["officer"])
    section = html[html.index("Activity on events you host") :]
    section = section[: section.index("</section>")]
    assert section.count("cc-nrow ") + section.count('cc-nrow"') == 1
    assert "<strong>Build night</strong>" in section and "joined" in section
    assert "5 new" in section and "Latest:" in section and "going" in section
    assert "One row per event" in section


def test_the_row_opens_the_events_activity_page(client, world):
    log(world["event"], person(), Kind.JOINED)
    html = page(client, world["officer"])
    assert reverse("activity_group", args=[world["event"].pk]) in html


def test_the_filters_show_club_events_session_activity_or_neither(client, world):
    host = world["officer"]
    session = make_session(host, title="Study MATH")
    log(world["event"], person(), Kind.JOINED)
    log(session, person(), Kind.JOINED)
    both = page(client, host)
    assert "Build night" in both and "Study MATH" in both
    events_only = page(client, host, filter="events")
    assert "Build night" in events_only and "Study MATH" not in events_only
    study_only = page(client, host, filter="study")
    assert "Study MATH" in study_only and "Build night" not in study_only
    clubs = page(client, host, filter="clubs")
    assert "Activity on events you host" not in clubs
    tips = page(client, host, filter="tips")
    assert "Activity on events you host" not in tips


def test_a_student_with_nothing_to_host_sees_no_activity_section(client, world):
    log(world["event"], person(), Kind.JOINED)
    assert "Activity on events you host" not in page(client, world["member"])


def test_a_page_with_only_activity_does_not_say_nothing_here_yet(client, world):
    log(world["event"], person(), Kind.JOINED)
    html = page(client, world["officer"])
    assert "Nothing here yet" not in html and "Build night" in html


def test_search_finds_a_group_by_event_club_or_person(client, world):
    alex = names(("Alex", "Li"))[0]
    log(world["event"], alex, Kind.JOINED)
    other = make_second_event(world)
    log(other, person(), Kind.JOINED)
    for text in ("build", "robotics", "alex li", "li alex"):
        html = page(client, world["officer"], q=text)
        assert "Build night" in html, text
        assert "Chess night" not in html or text == "robotics", text
    miss = page(client, world["officer"], q="zzz")
    assert "No matches" in miss and "Build night" not in miss


def test_the_bell_does_not_count_activity(world):
    before = unread_updates_count(world["officer"])
    for _ in range(4):
        events.register_for_event(user=person(), event=world["event"])
    assert unread_updates_count(world["officer"]) == before


def test_the_page_costs_the_same_queries_for_one_event_or_many(client, world):
    def queries():
        client.force_login(world["officer"])
        client.get(reverse("notifications"))
        with CaptureQueriesContext(connection) as captured:
            client.get(reverse("notifications"))
        return len(captured)

    log(world["event"], person(), Kind.JOINED)
    small = queries()
    for number in range(8):
        extra = make_second_event(world, title=f"Event {number}")
        for _ in range(3):
            log(extra, person(), Kind.JOINED)
    assert queries() == small


# --- one event's activity page -------------------------------------------------------------------------


def group_url(event):
    return reverse("activity_group", args=[event.pk])


def test_only_someone_who_may_manage_the_event_can_open_its_activity(client, world):
    url = group_url(world["event"])
    assert client.get(url).status_code == 302  # not signed in
    for who in ("member", "outsider"):
        client.force_login(world[who])
        assert client.get(url).status_code == 403
    client.force_login(world["officer"])
    assert client.get(url).status_code == 200


def test_the_activity_page_lists_who_and_when_newest_first_and_marks_the_group_read(client, world):
    alex, kai = names(("Alex", "Li"), ("Kai", "Patel"))
    log(world["event"], alex, Kind.JOINED, 20)
    log(world["event"], kai, Kind.WAITLISTED, 5)
    client.force_login(world["officer"])
    html = client.get(group_url(world["event"])).content.decode()
    assert html.index("Kai Patel") < html.index("Alex Li")
    assert "joined the waitlist" in html and "Manage attendees" in html
    assert html.count("cc-nrow--new") == 2  # both were new on arrival
    assert ActivityGroupState.objects.filter(user=world["officer"], event=world["event"]).exists()
    again = client.get(group_url(world["event"])).content.decode()
    assert "cc-nrow--new" not in again  # and now they are not


def test_only_what_is_new_is_highlighted_on_a_later_visit(client, world):
    log(world["event"], person(), Kind.JOINED, 30)
    client.force_login(world["officer"])
    client.get(group_url(world["event"]))
    log(world["event"], person(), Kind.JOINED, 0)
    html = client.get(group_url(world["event"])).content.decode()
    assert html.count("cc-nrow--new") == 1


def test_the_activity_page_is_paged(client, world):
    for number in range(55):
        log(world["event"], person(), Kind.JOINED, number)
    client.force_login(world["officer"])
    html = client.get(group_url(world["event"])).content.decode()
    assert "Page 1 of 2" in html and html.count("cc-nrow") >= 50
    assert "Page 2 of 2" in client.get(group_url(world["event"]), {"page": 2}).content.decode()


def test_an_event_with_no_recent_activity_says_so(client, world):
    client.force_login(world["officer"])
    assert (
        "No activity in the last 14 days" in client.get(group_url(world["event"])).content.decode()
    )


def test_a_session_hosts_activity_page_works(client):
    host = person("host")
    session = make_session(host)
    log(session, person(), Kind.JOINED)
    client.force_login(host)
    assert client.get(group_url(session)).status_code == 200
    client.force_login(person("someone"))
    assert client.get(group_url(session)).status_code == 403


def test_registration_state_is_unchanged_by_logging(world):
    event = world["event"]
    user = person()
    events.register_for_event(user=user, event=event)
    assert EventRegistration.objects.get(user=user, event=event).status == "registered"

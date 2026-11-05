"""Phase 16 v2, step 2: a booked slot IS a study session and the first booker hosts it."""

import itertools
import threading
from datetime import date, datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connection
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from resources import bans, events, rooms
from resources.accounts import mark_email_confirmed
from resources.calendar_links import event_ics
from resources.events import register_for_event, unregister_from_event, visible_events_for
from resources.friends import accept_friendship, request_friendship
from resources.models import (
    Building,
    Event,
    EventRegistration,
    Notification,
    RoomBooking,
    StudyRoom,
)

EASTERN = ZoneInfo("America/New_York")
User = get_user_model()
_n = itertools.count(1)
NOW = datetime(2027, 1, 11, 12, 0, tzinfo=EASTERN)
TUESDAY = date(2027, 1, 12)


def at(hour, minute=0, day=TUESDAY):
    return datetime.combine(day, time(hour, minute), tzinfo=EASTERN)


def user(**kw):
    u = User.objects.create_user(username=f"u{next(_n)}", password="pw", **kw)
    mark_email_confirmed(u)
    return u


def room(**kw):
    b = Building.objects.create(
        name=f"Hall {next(_n)}",
        campus_number="1",
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
        building_type="academic",
        typical_open_time=time(8),
        typical_close_time=time(22),
    )
    fields = {"building": b, "name": f"Room {next(_n)}", "capacity": 4, "floor": "2"}
    fields.update(kw)
    return StudyRoom.objects.create(**fields)


def book(r, u, hour=10, n=2, **kw):
    return rooms.book_room(u, r, at(hour), n, now=NOW, **kw)


def join(event, u):
    """Join the way a student does, through the normal registration path. The session is in the
    future relative to the real clock only until 2027, so the clock is frozen here."""
    return register_for_event(user=u, event=event)


@pytest.fixture(autouse=True)
def freeze_registration_clock(monkeypatch):
    # register_for_event judges "has it ended" by the real clock; the sessions here are in 2027.
    real = timezone.now
    monkeypatch.setattr(events.timezone, "now", lambda: NOW if real() > NOW else real())


# --- the booking makes the session ---------------------------------------------------


@pytest.mark.django_db
def test_booking_creates_the_session_with_the_booker_as_registered_host():
    r, host = room(name="Study 4", floor="2", capacity=6), user()
    booking = book(r, host)
    event = booking.event
    assert event is not None and event.club_id is None
    assert (event.created_by, event.building, event.location_detail) == (
        host,
        r.building,
        "Study 4, floor 2",
    )
    assert (event.start_time, event.end_time) == (booking.start_time, booking.end_time)
    assert (event.capacity, event.visibility, event.title) == (6, "open", "Study 4 study session")
    assert event.event_type == Event.EventType.STUDY_GROUP
    reg = EventRegistration.objects.get(event=event, user=host)
    assert reg.status == "registered"


@pytest.mark.django_db
def test_title_can_be_chosen_up_to_80_characters_and_visibility_set():
    r, host = room(), user()
    ok = book(r, host, 10, 1, title="x" * 80, visibility="friends_only")
    assert ok.event.title == "x" * 80 and ok.event.visibility == "friends_only"
    with pytest.raises(ValidationError) as caught:
        book(r, host, 12, 1, title="x" * 81)
    assert caught.value.messages == [rooms.TITLE_TOO_LONG]
    assert RoomBooking.objects.count() == 1 and Event.objects.count() == 1


@pytest.mark.django_db
def test_a_failed_booking_leaves_no_session_behind():
    r, host = room(), user()
    book(r, host, 10, 2)
    with pytest.raises(ValidationError):
        book(r, user(), 10, 1)
    assert Event.objects.count() == 1


@pytest.mark.django_db
def test_a_hostile_title_is_escaped_on_the_page_and_in_the_calendar_file():
    r, host = room(), user()
    nasty = "<script>alert(1)</script>; a,b\\c"
    booking = book(r, host, title=nasty)
    client = Client()
    client.force_login(host)
    html = client.get(reverse("event_detail", args=[booking.event.pk])).content.decode()
    assert "<script>alert(1)</script>" not in html and "&lt;script&gt;" in html
    ics = event_ics(booking.event, event_url="https://x/e/1")
    assert (
        "SUMMARY:<script>alert(1)\;" not in ics and "\;" in ics and "\\," in ics and "\\\\" in ics
    )


@pytest.mark.django_db(transaction=True)
def test_two_first_bookers_racing_get_exactly_one_host_and_one_session():
    r = room()
    a, b = user(), user()
    barrier, outcomes = threading.Barrier(2), []

    def attempt(u):
        try:
            barrier.wait(timeout=10)
            book(r, u, 10, 2)
            outcomes.append("booked")
        except ValidationError as error:
            outcomes.append(error.messages[0])
        finally:
            connection.close()

    threads = [threading.Thread(target=attempt, args=(u,)) for u in (a, b)]
    [t.start() for t in threads]
    [t.join(timeout=30) for t in threads]
    assert sorted(outcomes) == sorted(["booked", rooms.SLOT_TAKEN])
    assert (
        Event.objects.count() == 1 and RoomBooking.objects.filter(status="confirmed").count() == 1
    )
    event = Event.objects.get()
    assert EventRegistration.objects.filter(event=event, status="registered").count() == 1
    assert RoomBooking.objects.get().user == event.created_by


# --- the host leaves -----------------------------------------------------------------


def session_with_members(n_members, **kw):
    r, host = room(**kw), user()
    booking = book(r, host)
    members = []
    for _ in range(n_members):
        m = user()
        join(booking.event, m)
        members.append(m)
    return r, host, booking, members


@pytest.mark.django_db
def test_host_leaving_promotes_the_earliest_member_and_the_slot_stays_taken():
    r, host, booking, (first, second) = session_with_members(2)
    unregister_from_event(user=host, event=booking.event)
    booking.refresh_from_db()
    booking.event.refresh_from_db()
    assert booking.status == "confirmed"
    assert (booking.user, booking.event.created_by) == (first, first)
    assert EventRegistration.objects.get(event=booking.event, user=host).status == "cancelled"
    [note] = Notification.objects.filter(user=first, type="room_host")
    assert booking.event.title in note.message and "now the host" in note.message
    with pytest.raises(ValidationError) as caught:
        book(r, user(), 10, 1)
    assert caught.value.messages == [rooms.SLOT_TAKEN]


@pytest.mark.django_db
def test_promotion_skips_suspended_removed_and_inactive_members():
    r, host, booking, (suspended, removed, inactive, good) = session_with_members(4, capacity=8)
    bans.ban_user(suspended, by=user(is_staff=True), reason="x")
    events.officer_remove_attendee(actor=host, event=booking.event, user=removed)
    inactive.is_active = False
    inactive.save()
    booking.refresh_from_db()
    assert booking.user == host  # suspending a plain member changes nothing
    unregister_from_event(user=host, event=booking.event)
    booking.refresh_from_db()
    assert booking.user == good and booking.event.created_by == good


@pytest.mark.django_db
def test_the_last_person_leaving_frees_the_slot_at_once():
    r, host, booking, _ = session_with_members(0)
    unregister_from_event(user=host, event=booking.event)
    booking.refresh_from_db()
    booking.event.refresh_from_db()
    assert (booking.status, booking.event.status) == ("cancelled", "cancelled")
    assert book(r, user(), 10, 2).status == "confirmed"


@pytest.mark.django_db
def test_a_removed_member_cannot_rejoin_and_is_never_promoted():
    r, host, booking, (m,) = session_with_members(1)
    events.officer_remove_attendee(actor=host, event=booking.event, user=m)
    with pytest.raises(ValidationError):
        join(booking.event, m)
    unregister_from_event(user=host, event=booking.event)
    booking.refresh_from_db()
    assert booking.status == "cancelled"  # nobody eligible was left


@pytest.mark.django_db
def test_host_cancelling_the_session_notifies_everyone_and_frees_the_slot():
    r, host, booking, (a, b) = session_with_members(2)
    events.cancel_event(actor=host, event=booking.event)
    booking.refresh_from_db()
    assert booking.status == "cancelled"
    for member in (a, b):
        assert Notification.objects.filter(user=member, type="event_cancelled").count() == 1
    assert book(r, user(), 10, 2).status == "confirmed"


@pytest.mark.django_db
def test_only_the_host_can_cancel_the_session_and_a_member_cannot():
    r, host, booking, (m,) = session_with_members(1)
    with pytest.raises(ValidationError):
        events.cancel_event(actor=m, event=booking.event)


@pytest.mark.django_db
def test_a_suspended_host_hands_the_session_over_and_unsuspending_does_not_restore_it():
    r, host, booking, (m,) = session_with_members(1)
    ban = bans.ban_user(host, by=user(is_staff=True), reason="x")
    booking.refresh_from_db()
    assert booking.user == m and booking.event.created_by == m
    (
        bans.lift_ban(ban, by=user(is_staff=True))
        if "by" in bans.lift_ban.__code__.co_varnames
        else bans.lift_ban(ban)
    )
    booking.refresh_from_db()
    assert booking.user == m


@pytest.mark.django_db
def test_a_suspended_host_with_nobody_else_frees_the_slot():
    r, host, booking, _ = session_with_members(0)
    bans.ban_user(host, by=user(is_staff=True), reason="x")
    booking.refresh_from_db()
    assert booking.status == "cancelled"
    book(r, user(), 10, 2)


@pytest.mark.django_db
def test_deleting_a_host_hands_the_session_over_instead_of_stranding_it():
    r, host, booking, (m,) = session_with_members(1)
    host.delete()
    booking.refresh_from_db()
    booking.event.refresh_from_db()
    assert booking.user == m and booking.event.created_by == m
    assert booking.status == "confirmed" and booking.event.status == "active"


@pytest.mark.django_db
def test_deleting_the_only_member_frees_the_room():
    r, host, booking, _ = session_with_members(0)
    host.delete()
    assert not RoomBooking.objects.filter(status="confirmed").exists()
    assert book(r, user(), 10, 2)


@pytest.mark.django_db
def test_a_member_leaving_is_just_a_leave_and_the_host_stays():
    r, host, booking, (m,) = session_with_members(1)
    unregister_from_event(user=m, event=booking.event)
    booking.refresh_from_db()
    assert booking.user == host and booking.status == "confirmed"


@pytest.mark.django_db(transaction=True)
def test_a_host_leaving_while_someone_joins_never_strands_the_session():
    r, host, booking, _ = session_with_members(0)
    joiner = user()
    barrier, outcome = threading.Barrier(2), {}

    def leave():
        try:
            barrier.wait(timeout=10)
            unregister_from_event(user=host, event=booking.event)
        finally:
            connection.close()

    def do_join():
        try:
            barrier.wait(timeout=10)
            join(booking.event, joiner)
            outcome["join"] = "joined"
        except ValidationError as error:
            outcome["join"] = error.messages[0]
        finally:
            connection.close()

    threads = [threading.Thread(target=leave), threading.Thread(target=do_join)]
    [t.start() for t in threads]
    [t.join(timeout=30) for t in threads]
    booking.refresh_from_db()
    event = Event.objects.get(pk=booking.event_id)
    members = EventRegistration.objects.filter(event=event, status="registered")
    if booking.status == "confirmed":  # the join landed first and was promoted
        assert outcome["join"] == "joined"
        assert list(members.values_list("user", flat=True)) == [joiner.pk] == [booking.user_id]
        assert event.created_by == joiner and event.status == "active"
    else:  # the leave won, the session was cancelled, the join was refused
        assert event.status == "cancelled" and not members.exists()
        assert outcome["join"] == events.EVENT_NOT_ACCEPTING_REGISTRATIONS


# --- friends-only after a host change ---------------------------------------------------


def befriend(a, b):
    request_friendship(requester=a, addressee=b)
    accept_friendship(actor=b, other=a)


@pytest.mark.django_db
def test_after_a_host_change_people_already_in_keep_access_and_only_new_joins_are_checked():
    r, host, booking, _ = session_with_members(0)
    friend_of_host, member_two = user(), user()
    befriend(host, friend_of_host)
    befriend(host, member_two)
    booking.event.visibility = "friends_only"
    booking.event.save()
    join(booking.event, friend_of_host)  # earliest after the host
    join(booking.event, member_two)
    unregister_from_event(user=host, event=booking.event)
    booking.event.refresh_from_db()
    assert booking.event.created_by == friend_of_host
    # member_two is not friends with the NEW host, but was already in: still sees and keeps it.
    assert booking.event in visible_events_for(member_two)
    assert (
        EventRegistration.objects.get(event=booking.event, user=member_two).status == "registered"
    )
    # A stranger and the old host (not a friend of the new host) cannot join now...
    with pytest.raises(ValidationError) as caught:
        join(booking.event, user())
    assert caught.value.messages == [events.FRIENDS_ONLY_SESSION]
    # ...but a friend of the NEW host can.
    newcomer = user()
    befriend(friend_of_host, newcomer)
    join(booking.event, newcomer)


@pytest.mark.django_db
def test_someone_never_registered_does_not_see_a_friends_only_session():
    r, host, booking, _ = session_with_members(0)
    booking.event.visibility = "friends_only"
    booking.event.save()
    assert booking.event not in visible_events_for(user())
    assert booking.event not in visible_events_for(None)


@pytest.mark.django_db
def test_a_hostile_title_is_escaped_in_the_html_of_the_cancellation_email(
    django_capture_on_commit_callbacks, settings, monkeypatch
):
    from resources import emailing

    settings.EMAIL_IN_BACKGROUND = False
    rendered = []
    real = emailing.render_email

    def spy(kind, template, context):
        html, text = real(kind, template, context)
        rendered.append(html)
        return html, text

    monkeypatch.setattr(emailing, "render_email", spy)
    r, host = room(), user()
    booking = book(r, host, title="<script>alert(1)</script>")
    join(booking.event, user(email="member@charlotte.edu"))
    with django_capture_on_commit_callbacks(execute=True):
        events.cancel_event(actor=host, event=booking.event)
    assert rendered, "no email was rendered, so this test checked nothing"
    assert all("<script>alert(1)</script>" not in html for html in rendered)
    assert any("&lt;script&gt;" in html for html in rendered)


# --- what the host can do ---------------------------------------------------------------


def client_for(u):
    c = Client()
    c.force_login(u)
    return c


@pytest.mark.django_db
def test_host_edits_title_description_and_visibility_but_not_the_room_facts():
    r, host, booking, _ = session_with_members(0)
    event = booking.event
    before = (
        event.start_time,
        event.end_time,
        event.building_id,
        event.location_detail,
        event.capacity,
    )
    response = client_for(host).post(
        reverse("event_edit", args=[event.pk]),
        {
            "title": "Renamed",
            "description": "Bring notes",
            "visibility": "friends_only",
            "meeting_mode": "online",
            "building": "",
            "location_detail": "somewhere else",
            "start_time": "2030-01-01T10:00",
            "end_time": "2030-01-01T11:00",
            "capacity": 99,
            "waitlist_cap": 5,
            "course_tag": "",
            "external_link": "",
        },
    )
    assert response.status_code == 302
    event.refresh_from_db()
    assert (event.title, event.description, event.visibility) == (
        "Renamed",
        "Bring notes",
        "friends_only",
    )
    assert (
        event.start_time,
        event.end_time,
        event.building_id,
        event.location_detail,
        event.capacity,
    ) == before
    assert event.meeting_mode == "in_person" and event.waitlist_cap == 0


@pytest.mark.django_db
def test_renaming_over_80_characters_is_refused_on_the_edit_page():
    r, host, booking, _ = session_with_members(0)
    page = client_for(host).get(reverse("event_edit", args=[booking.event.pk]))
    assert page.status_code == 200
    response = client_for(host).post(
        reverse("event_edit", args=[booking.event.pk]),
        {"title": "y" * 81, "visibility": "open", "meeting_mode": "in_person"},
    )
    assert response.status_code == 200
    booking.event.refresh_from_db()
    assert booking.event.title != "y" * 81


@pytest.mark.django_db
def test_a_plain_member_cannot_edit_the_session():
    r, host, booking, (m,) = session_with_members(1)
    response = client_for(m).post(
        reverse("event_edit", args=[booking.event.pk]), {"title": "Hijack", "visibility": "open"}
    )
    assert response.status_code == 403
    booking.event.refresh_from_db()
    assert booking.event.title != "Hijack"


@pytest.mark.django_db
def test_host_can_invite_a_friend_and_remove_a_member():
    r, host, booking, (m,) = session_with_members(1)
    friend = user()
    befriend(host, friend)
    events.invite_to_session(actor=host, event=booking.event, user=friend)
    assert EventRegistration.objects.get(event=booking.event, user=friend).status == "invited"
    events.officer_remove_attendee(actor=host, event=booking.event, user=m)
    assert EventRegistration.objects.get(event=booking.event, user=m).status == "removed_by_officer"


@pytest.mark.django_db
def test_the_new_host_after_a_handover_has_the_host_permissions():
    r, host, booking, (m,) = session_with_members(1)
    unregister_from_event(user=host, event=booking.event)
    fresh = Event.objects.get(pk=booking.event_id)
    assert events.user_can_manage_event(m, fresh)
    assert not events.user_can_manage_event(host, fresh)
    response = client_for(m).post(
        reverse("event_edit", args=[booking.event.pk]), {"title": "New host", "visibility": "open"}
    )
    assert response.status_code == 302

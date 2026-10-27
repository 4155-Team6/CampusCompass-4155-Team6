"""Event and club emails (task 14, docs/redesign/Email-Preview.dc.html): which actions send mail,
to whom, that the per-kind choices and the unconfirmed-address rule hold, that reminders go out once,
and that routine joins and leaves send nothing."""

from datetime import timedelta
from itertools import count

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import call_command
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from resources import announcements, clubs, event_emails, events
from resources.clubs import seed_default_roles
from resources.models import (
    Building,
    Club,
    ClubAnnouncement,
    ClubMembership,
    EmailLog,
    EmailPreference,
    Event,
    EventRegistration,
    ProfileDetails,
)

pytestmark = pytest.mark.django_db
User = get_user_model()
_counter = count(1)
Status = EventRegistration.Status


@pytest.fixture(autouse=True)
def quiet_world(settings):
    settings.EMAIL_IN_BACKGROUND = False
    settings.SITE_URL = "https://compass.example"
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def commits(django_capture_on_commit_callbacks):
    """Run ``with commits():`` around an action so its after-commit emails are sent."""
    return lambda: django_capture_on_commit_callbacks(execute=True)


def person(name=None):
    name = name or f"user{next(_counter)}"
    return User.objects.create_user(name, f"{name}@charlotte.edu", "pw")


def join_club(user, club, rank):
    ClubMembership.objects.create(
        user=user, club=club, role=club.roles.get(rank=rank), status=ClubMembership.Status.ACTIVE
    )


def make_club(name="Robotics"):
    club = Club.objects.create(name=name, status=Club.Status.APPROVED)
    seed_default_roles(club)
    return club


def make_event(club=None, *, hours_ahead=72, **fields):
    start = timezone.now() + timedelta(hours=hours_ahead)
    fields.setdefault("title", "Build night")
    return Event.objects.create(
        club=club, start_time=start, end_time=start + timedelta(hours=2), **fields
    )


def register(user, event, status=Status.REGISTERED, position=None):
    return EventRegistration.objects.create(
        user=user, event=event, status=status, waitlist_position=position
    )


def sent(kind=None, to=None):
    rows = EmailLog.objects.filter(status=EmailLog.Status.SENT)
    if kind:
        rows = rows.filter(kind=kind)
    if to:
        rows = rows.filter(to=to.email)
    return list(rows)


def skipped(kind):
    return list(EmailLog.objects.filter(kind=kind, status=EmailLog.Status.SKIPPED))


def opt(user, kind, enabled):
    EmailPreference.objects.update_or_create(user=user, kind=kind, defaults={"enabled": enabled})


@pytest.fixture
def world():
    club = make_club()
    officer, president = person("officer"), person("president")
    join_club(officer, club, 3)
    join_club(president, club, 1)
    return {
        "club": club,
        "officer": officer,
        "president": president,
        "event": make_event(club, capacity=2, waitlist_cap=5),
    }


# --- cancelled -----------------------------------------------------------------------------------


def test_cancelling_emails_every_registered_and_waitlisted_person(world, commits):
    event = world["event"]
    going, waiting, left = person(), person(), person()
    register(going, event)
    register(waiting, event, Status.WAITLISTED, 1)
    register(left, event, Status.CANCELLED)
    with commits():
        events.cancel_event(actor=world["officer"], event=event)
    assert {row.to for row in sent("event_changed")} == {going.email, waiting.email}
    row = sent("event_changed", going)[0]
    assert row.subject == "Cancelled: Build night"
    assert "was cancelled by the organizers" in row.body
    assert "Find another event (https://compass.example/events/)" in row.body


def test_a_cancelled_event_with_nobody_registered_sends_nothing(world, commits):
    with commits():
        events.cancel_event(actor=world["officer"], event=world["event"])
    assert EmailLog.objects.count() == 0


def test_nothing_is_sent_when_the_cancel_is_rolled_back(world, commits):
    going = person()
    register(going, world["event"])
    with commits():
        with pytest.raises(RuntimeError, match="boom"):
            with transaction.atomic():
                events.cancel_event(actor=world["officer"], event=world["event"])
                raise RuntimeError("boom")
    assert EmailLog.objects.count() == 0
    world["event"].refresh_from_db()
    assert world["event"].status == Event.Status.ACTIVE


def test_someone_who_turned_the_kind_off_gets_no_cancellation_email(world, commits):
    going = person()
    register(going, world["event"])
    opt(going, "event_changed", False)
    with commits():
        events.cancel_event(actor=world["officer"], event=world["event"])
    assert sent() == []
    assert len(skipped("event_changed")) == 1


def test_an_unconfirmed_address_gets_no_event_email(world, commits, settings):
    settings.EMAIL_VERIFICATION_REQUIRED = True
    going = person()
    ProfileDetails.objects.filter(user=going).update(email_verified=False)
    register(going, world["event"])
    with commits():
        events.cancel_event(actor=world["officer"], event=world["event"])
    assert sent() == []
    assert "not confirmed" in skipped("event_changed")[0].error


# --- changed -------------------------------------------------------------------------------------


def edit(client, user, event, **changes):
    fields = {
        "title": event.title,
        "description": "",
        "event_type": event.event_type,
        "start_time": timezone.localtime(event.start_time).strftime("%Y-%m-%dT%H:%M"),
        "end_time": timezone.localtime(event.end_time).strftime("%Y-%m-%dT%H:%M"),
        "capacity": event.capacity or "",
        "waitlist_cap": event.waitlist_cap,
        "location_detail": event.location_detail,
        "meeting_mode": event.meeting_mode,
    }
    fields.update(changes)
    client.force_login(user)
    return client.post(reverse("event_edit", args=[event.pk]), fields)


def test_moving_an_event_emails_registrants_the_old_and_new_time(world, client, commits):
    event = world["event"]
    going = person()
    register(going, event)
    later = timezone.localtime(event.start_time + timedelta(days=1))
    with commits():
        response = edit(
            client,
            world["officer"],
            event,
            start_time=later.strftime("%Y-%m-%dT%H:%M"),
            end_time=(later + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M"),
        )
    assert response.status_code == 302
    row = sent("event_changed", going)[0]
    assert row.subject == "Changed: Build night"
    assert "New time:" in row.body and "(was " in row.body
    assert "New place" not in row.body


def test_changing_the_place_says_so(world, client, commits):
    event = world["event"]
    going = person()
    register(going, event)
    with commits():
        edit(client, world["officer"], event, location_detail="Cone 210")
    assert "New place: Cone 210 (was Place to be announced)" in sent("event_changed")[0].body


def test_editing_only_the_description_sends_nothing(world, client, commits):
    register(person(), world["event"])
    with commits():
        edit(client, world["officer"], world["event"], description="A new blurb")
    assert EmailLog.objects.count() == 0


def test_an_invalid_edit_sends_nothing(world, client, commits):
    register(person(), world["event"])
    with commits():
        response = edit(client, world["officer"], world["event"], title="", location_detail="X")
    assert response.status_code == 200
    assert EmailLog.objects.count() == 0


def test_a_change_to_a_finished_event_sends_nothing(world, client, commits):
    past = make_event(world["club"], hours_ahead=-48)
    register(person(), past)  # still open: the job that completes registrations has not run
    with commits():
        edit(client, world["officer"], past, location_detail="Cone 210")
    assert EmailLog.objects.count() == 0


def test_a_change_to_an_archived_event_sends_nothing(world, client, commits):
    register(person(), world["event"])
    Event.objects.filter(pk=world["event"].pk).update(status=Event.Status.ARCHIVED)
    with commits():
        edit(client, world["officer"], world["event"], location_detail="Cone 210")
    assert EmailLog.objects.count() == 0


def test_change_emails_go_only_to_open_registrations(world, client, commits):
    event = world["event"]
    going, gone = person(), person()
    register(going, event)
    register(gone, event, Status.REMOVED_BY_OFFICER)
    with commits():
        edit(client, world["officer"], event, location_detail="Cone 210")
    assert [row.to for row in sent("event_changed")] == [going.email]


# --- removed and waitlist ------------------------------------------------------------------------


def test_removing_an_attendee_emails_them(world, commits):
    attendee = person()
    register(attendee, world["event"])
    with commits():
        events.officer_remove_attendee(actor=world["officer"], event=world["event"], user=attendee)
    row = sent("event_changed", attendee)[0]
    assert row.subject == "Removed from Build night"
    assert "can't register for this event again" in row.body


def test_a_seat_opening_up_emails_the_first_person_on_the_waitlist(world, commits):
    event = world["event"]
    first, second, third = person(), person(), person()
    register(first, event)
    register(second, event)
    register(third, event, Status.WAITLISTED, 1)
    with commits():
        events.unregister_from_event(user=first, event=event)
    row = sent("waitlist_promotion")[0]
    assert row.to == third.email
    assert row.subject == "You're in: Build night"
    assert "A seat opened up for Build night." in row.body
    assert len(sent()) == 1  # the person who left is not emailed


def test_an_organizer_admitting_a_waitlisted_person_says_who_did_it(world, commits):
    event = world["event"]
    waiting = person()
    register(waiting, event, Status.WAITLISTED, 1)
    with commits():
        events.admit_past_capacity(actor=world["officer"], event=event, user=waiting)
    assert "An organizer added you to Build night." in sent("waitlist_promotion")[0].body


def test_an_organizer_adding_someone_who_was_not_waiting_sends_nothing(world, commits):
    with commits():
        events.admit_past_capacity(actor=world["officer"], event=world["event"], user=person())
    assert EmailLog.objects.count() == 0


def test_the_waitlist_email_respects_the_students_choice(world, commits):
    event = world["event"]
    leaver, waiting = person(), person()
    register(leaver, event)
    register(waiting, event, Status.WAITLISTED, 1)
    opt(waiting, "waitlist_promotion", False)
    with commits():
        events.unregister_from_event(user=leaver, event=event)
    assert sent() == []


def test_emails_wait_for_the_commit(world, django_capture_on_commit_callbacks):
    register(person(), world["event"])
    with django_capture_on_commit_callbacks(execute=False) as callbacks:
        events.cancel_event(actor=world["officer"], event=world["event"])
    assert EmailLog.objects.count() == 0
    for callback in callbacks:
        callback()
    assert len(sent("event_changed")) == 1


# --- routine joins and leaves send nothing -------------------------------------------------------


def test_joining_leaving_and_filling_up_send_no_email(world, commits):
    event = world["event"]
    users = [person() for _ in range(4)]
    with commits():
        for user in users:
            events.register_for_event(user=user, event=event)  # two seats, then the waitlist
        events.unregister_from_event(user=users[3], event=event)  # a waitlisted person leaves
    assert EmailLog.objects.count() == 0
    assert mail.outbox == []


# --- reminders -----------------------------------------------------------------------------------


def due_event(minutes_ahead, club=None, **fields):
    start = timezone.now() + timedelta(minutes=minutes_ahead)
    return Event.objects.create(
        club=club, title="Robotics build night", start_time=start,
        end_time=start + timedelta(hours=2), **fields,
    )  # fmt: skip


def test_an_hour_reminder_goes_to_registered_people_for_events_starting_within_the_hour():
    event = due_event(58)
    going, waiting = person(), person()
    register(going, event)
    register(waiting, event, Status.WAITLISTED, 1)
    assert event_emails.send_reminder_emails() == 1
    rows = sent("reminder_hour")
    assert [row.to for row in rows] == [going.email]
    assert rows[0].subject == "Starting in 1 hour: Robotics build night"
    assert "View event (https://compass.example/events/" in rows[0].body


def test_a_late_registration_is_told_the_real_number_of_minutes():
    event = due_event(20)
    register(person(), event)
    event_emails.send_reminder_emails()
    assert sent("reminder_hour")[0].subject == "Starting in 20 minutes: Robotics build night"


def test_reminders_cover_club_events_as_well_as_sessions(world):
    club_event = due_event(40, world["club"])
    session = due_event(40)
    register(person(), club_event)
    register(person(), session)
    assert event_emails.send_reminder_emails() == 2


def test_a_reminder_is_sent_once_however_often_the_job_runs():
    register(person(), due_event(40))
    assert event_emails.send_reminder_emails() == 1
    assert event_emails.send_reminder_emails() == 0
    assert len(sent("reminder_hour")) == 1


def test_two_runs_overlapping_do_not_email_the_same_registration_twice(monkeypatch):
    event = due_event(40)
    register(person(), event)
    register(person(), event)
    real, nested = event_emails._send_reminder, []

    def send_and_overlap(registration, kind, now):
        if not nested:  # while the first run is mid-way, a second run starts and finishes
            nested.append(event_emails.send_reminder_emails())
        real(registration, kind, now)

    monkeypatch.setattr(event_emails, "_send_reminder", send_and_overlap)
    event_emails.send_reminder_emails()
    assert len(sent("reminder_hour")) == 2


def test_a_claimed_reminder_is_not_resent_after_the_student_turns_it_off_and_on():
    user = person()
    register(user, due_event(40))
    opt(user, "reminder_hour", False)
    event_emails.send_reminder_emails()
    assert sent() == []
    opt(user, "reminder_hour", True)
    assert event_emails.send_reminder_emails() == 0
    assert sent() == []


def test_events_further_away_cancelled_or_already_started_get_no_hour_reminder(world):
    register(person(), due_event(120))
    register(person(), due_event(-5))
    gone = due_event(30, status=Event.Status.CANCELLED)
    register(person(), gone)
    event_emails.send_reminder_emails()
    assert sent("reminder_hour") == []


def test_the_day_before_reminder_is_off_unless_the_student_opted_in():
    event = due_event(60 * 20)
    default_user, opted_in = person(), person()
    register(default_user, event)
    register(opted_in, event)
    opt(opted_in, "reminder_day", True)
    assert event_emails.send_reminder_emails() == 2
    assert [row.to for row in sent("reminder_day")] == [opted_in.email]
    assert sent("reminder_day")[0].subject == "Tomorrow: Robotics build night"
    assert len(skipped("reminder_day")) == 1


def test_a_day_reminder_does_not_stop_the_hour_reminder_later():
    event = due_event(60 * 20)
    user = person()
    registration = register(user, event)
    opt(user, "reminder_day", True)
    event_emails.send_reminder_emails()
    Event.objects.filter(pk=event.pk).update(start_time=timezone.now() + timedelta(minutes=30))
    assert event_emails.send_reminder_emails() == 1
    registration.refresh_from_db()
    assert registration.hour_reminder_emailed_at and registration.day_reminder_emailed_at
    assert len(sent("reminder_hour")) == 1


def test_the_reminder_command_sends_the_emails_and_the_in_app_reminders():
    session = due_event(20)
    user = person()
    register(user, session)
    call_command("send_session_reminders")
    assert len(sent("reminder_hour")) == 1
    registration = EventRegistration.objects.get(user=user)
    assert registration.reminder_sent is True


# --- clubs ---------------------------------------------------------------------------------------


def test_approving_a_join_request_emails_the_student(world, commits):
    club, student = world["club"], person()
    ClubMembership.objects.create(user=student, club=club, status=ClubMembership.Status.REQUESTED)
    with commits():
        clubs.approve_join_request(actor=world["president"], club=club, user=student)
    row = sent("club_requests", student)[0]
    assert row.subject == "You're in: Robotics"
    assert "You're now a member of Robotics." in row.body


def test_declining_a_join_request_emails_the_student(world, commits):
    club, student = world["club"], person()
    ClubMembership.objects.create(user=student, club=club, status=ClubMembership.Status.REQUESTED)
    with commits():
        clubs.decline_join_request(actor=world["president"], club=club, user=student)
    assert "declined your request" in sent("club_requests", student)[0].body


def test_a_club_decision_goes_to_whoever_submitted_it(commits):
    submitter = person()
    admin = person("admin")
    approved = Club.objects.create(name="Chess", submitted_by=submitter)
    rejected = Club.objects.create(name="Go", submitted_by=submitter)
    with commits():
        clubs.approve_club(approved, approved_by=admin)
        clubs.reject_club(rejected, reason="Too similar to Chess")
    subjects = {row.subject for row in sent("club_requests", submitter)}
    assert subjects == {"Approved: Chess", "Not approved: Go"}
    rejection = [row for row in sent("club_requests") if row.subject.startswith("Not")][0]
    assert "Reason: Too similar to Chess" in rejection.body


def test_a_club_with_no_known_submitter_sends_nothing(commits):
    club = Club.objects.create(name="Chess")
    with commits():
        clubs.approve_club(club, approved_by=person("admin"))
    assert EmailLog.objects.count() == 0


def test_a_presidency_nomination_emails_the_nominee(commits):
    club = make_club()
    president, nominee = person("president"), person("nominee")
    join_club(president, club, 1)
    join_club(nominee, club, 2)
    with commits():
        clubs.leave_club(user=president, club=club)
    row = sent("club_requests", nominee)[0]
    assert row.subject == "Nominated as president of Robotics"


def test_a_student_can_turn_club_request_emails_off(world, commits):
    club, student = world["club"], person()
    ClubMembership.objects.create(user=student, club=club, status=ClubMembership.Status.REQUESTED)
    opt(student, "club_requests", False)
    with commits():
        clubs.approve_join_request(actor=world["president"], club=club, user=student)
    assert sent() == []


# --- pinned announcements (opt-in only) ----------------------------------------------------------


def members_with_choices(world):
    club = world["club"]
    on, default, off = person("opted"), person("plain"), person("declined")
    for user in (on, default, off):
        join_club(user, club, 5)
    opt(on, "club_announcements", True)
    opt(off, "club_announcements", False)
    return on, default, off


def test_a_pinned_post_is_emailed_only_to_members_who_opted_in(world, commits):
    on, _default, _off = members_with_choices(world)
    with commits():
        announcements.post_announcement(
            actor=world["officer"], club=world["club"], title="Dues are due", body="Pay Friday",
            pinned=True,
        )  # fmt: skip
    rows = sent("club_announcements")
    assert [row.to for row in rows] == [on.email]
    assert rows[0].subject == "Pinned in Robotics: Dues are due"
    assert "Pay Friday" in rows[0].body
    assert EmailLog.objects.count() == 1  # members who did not opt in are not even looked at


def test_an_unpinned_post_sends_no_email_even_to_opted_in_members(world, commits):
    members_with_choices(world)
    with commits():
        announcements.post_announcement(
            actor=world["officer"], club=world["club"], title="Hello", pinned=False
        )
    assert EmailLog.objects.count() == 0


def test_pinning_an_existing_post_sends_it_but_pinning_it_again_does_not(world, commits):
    on, _default, _off = members_with_choices(world)
    post = announcements.post_announcement(
        actor=world["officer"], club=world["club"], title="Hello", pinned=False
    )
    with commits():
        announcements.set_pinned(actor=world["officer"], announcement=post, pinned=True)
        announcements.set_pinned(actor=world["officer"], announcement=post, pinned=True)
    assert [row.to for row in sent("club_announcements")] == [on.email]


def test_a_post_unpinned_before_the_job_runs_is_not_sent(world):
    members_with_choices(world)
    post = ClubAnnouncement.objects.create(
        club=world["club"], author=world["officer"], title="Gone", pinned=False
    )
    event_emails._send_pinned(post.pk)
    assert EmailLog.objects.count() == 0


def test_unpinning_sends_nothing(world, commits):
    members_with_choices(world)
    post = announcements.post_announcement(
        actor=world["officer"], club=world["club"], title="Hello", pinned=False
    )
    with commits():
        announcements.set_pinned(actor=world["officer"], announcement=post, pinned=False)
    assert EmailLog.objects.count() == 0


def test_the_author_is_not_emailed_about_their_own_post(world, commits):
    opt(world["officer"], "club_announcements", True)
    with commits():
        announcements.post_announcement(
            actor=world["officer"], club=world["club"], title="Hello", pinned=True
        )
    assert EmailLog.objects.count() == 0


def test_a_former_member_who_opted_in_gets_nothing(world, commits):
    club = world["club"]
    gone = person("gone")
    ClubMembership.objects.create(user=gone, club=club, status=ClubMembership.Status.REMOVED)
    opt(gone, "club_announcements", True)
    with commits():
        announcements.post_announcement(
            actor=world["officer"], club=club, title="Hello", pinned=True
        )
    assert sent() == []


def test_a_long_post_is_cut_to_an_excerpt(world, commits):
    on, _default, _off = members_with_choices(world)
    body = "word " * 200
    with commits():
        announcements.post_announcement(
            actor=world["officer"], club=world["club"], title="Long", body=body, pinned=True
        )
    text = sent("club_announcements")[0].body
    assert "…" in text and len(text) < len(body)


# --- the wording helpers -------------------------------------------------------------------------


def test_when_text_matches_the_board(settings):
    settings.TIME_ZONE = "America/New_York"
    tz = timezone.get_current_timezone()
    start = timezone.make_aware(timezone.datetime(2026, 10, 22, 18, 0), tz)
    event = Event(start_time=start, end_time=start + timedelta(minutes=150))
    assert event_emails.when_text(event) == "Thu, Oct 22, 6:00 to 8:30 PM"
    morning = Event(start_time=start - timedelta(hours=8), end_time=start - timedelta(hours=6))
    assert event_emails.when_text(morning) == "Thu, Oct 22, 10:00 AM to 12:00 PM"
    overnight = Event(start_time=start, end_time=start + timedelta(hours=8))
    assert event_emails.when_text(overnight) == "Thu, Oct 22, 6:00 PM to Fri, Oct 23, 2:00 AM"


def test_where_text_joins_room_building_and_detail():
    building = Building.objects.create(name="Woodward Hall", latitude=35.3, longitude=-80.7)
    event = Event(building=building, location_detail="2nd floor lounge")
    assert event_emails.where_text(event) == "Woodward Hall, 2nd floor lounge"
    assert event_emails.where_text(Event()) == "Place to be announced"


def test_the_email_footer_links_to_settings(world, commits):
    register(person(), world["event"])
    with commits():
        events.cancel_event(actor=world["officer"], event=world["event"])
    assert "Email settings (https://compass.example/profile/email/)" in sent()[0].body

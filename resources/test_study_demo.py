"""``seed_study_demo`` keeps the Study page populated without touching anything real or sending
anything."""

import random
from datetime import datetime, timedelta
from io import StringIO

import pytest
from django.contrib.auth.models import User
from django.core import mail
from django.core.exceptions import ValidationError
from django.core.management import CommandError, call_command
from django.utils import timezone

from resources import event_emails, events, rooms, study_demo
from resources.access import CAMPUS_TIME_ZONE
from resources.models import (
    Building,
    EmailLog,
    Event,
    EventRegistration,
    Notification,
    RoomBooking,
    StudyRoom,
)

pytestmark = pytest.mark.django_db

Status = EventRegistration.Status


def morning():
    """8 AM campus time tomorrow: in the future, with the whole day still ahead."""
    day = rooms.local_today() + timedelta(days=1)
    return datetime(day.year, day.month, day.day, 8, tzinfo=CAMPUS_TIME_ZONE)


@pytest.fixture
def demo_rooms():
    building = Building.objects.create(name="Atkins", latitude=35.3, longitude=-80.7)
    return [
        StudyRoom.objects.create(building=building, name=f"Demo {n}", capacity=8, is_demo=True)
        for n in range(4)
    ]


def run(now=None, target=10, **kwargs):
    return study_demo.seed(
        target=target, cleanup_days=2, now=now or morning(), rng=random.Random(1), **kwargs
    )


def upcoming():
    return Event.objects.filter(is_demo=True)


def make_session(*, host, start, is_demo=False, title="Real session"):
    return Event.objects.create(
        created_by=host,
        title=title,
        event_type=Event.EventType.STUDY_GROUP,
        start_time=start,
        end_time=start + timedelta(hours=1),
        capacity=5,
        is_demo=is_demo,
    )


def student(name="real_student"):
    return User.objects.create_user(name, f"{name}@charlotte.edu", "a-real-password-1")


def test_the_sessions_follow_the_variety_and_timing_rules(demo_rooms):
    now = morning()
    run(now)
    sessions = list(upcoming())
    assert len(sessions) == 10
    assert {s.meeting_mode for s in sessions} == set(Event.MeetingMode.values)
    today = rooms.local_today(now)
    days = [timezone.localtime(s.start_time).date() for s in sessions]
    assert days.count(today) >= 2
    for session in sessions:
        start = timezone.localtime(session.start_time)
        assert session.start_time > now
        assert (start.date() - today).days < 7
        assert start.minute in (0, 30) and 9 <= start.hour <= 21
        assert timedelta(minutes=60) <= session.end_time - session.start_time <= timedelta(hours=2)
        assert 3 <= session.capacity <= 8
        booked = RoomBooking.objects.filter(event=session, status="confirmed").count()
        assert booked == (0 if session.meeting_mode == "online" else 1)


def test_two_sessions_are_full_with_a_waitlist(demo_rooms):
    run()
    full = [s for s in upcoming() if study_demo._is_full_with_waitlist(s)]
    assert len(full) == 2


def test_running_twice_does_not_exceed_the_target(demo_rooms):
    run()
    second = run()
    assert second["created"] == [] and second["full"] == []
    assert upcoming().count() == 10
    assert User.objects.filter(username__startswith="demo_host_").count() == 6


def test_no_host_is_ever_in_two_places(demo_rooms):
    run(target=18)
    sessions = list(upcoming())
    for a in sessions:
        for b in sessions:
            if a.pk < b.pk and a.created_by_id == b.created_by_id:
                assert a.end_time <= b.start_time or b.end_time <= a.start_time


def test_real_rooms_are_never_booked():
    building = Building.objects.create(name="Atkins", latitude=35.3, longitude=-80.7)
    StudyRoom.objects.create(building=building, name="Real room", capacity=8)
    run()
    assert upcoming().count() == 10
    assert not RoomBooking.objects.exists()


def test_real_data_is_never_touched(demo_rooms):
    now = morning()
    host = student()
    old = make_session(host=host, start=now - timedelta(days=30))
    soon = make_session(host=host, start=now + timedelta(hours=3))
    before = list(Event.objects.filter(pk__in=[old.pk, soon.pk]).values())
    run(now)
    assert list(Event.objects.filter(pk__in=[old.pk, soon.pk]).values()) == before
    assert not EventRegistration.objects.filter(event__in=[old, soon]).exists()


def test_cleanup_removes_only_old_demo_sessions(demo_rooms):
    now = morning()
    host = student()
    old_demo = make_session(host=host, start=now - timedelta(days=4), is_demo=True)
    recent_demo = make_session(host=host, start=now - timedelta(days=1), is_demo=True)
    old_real = make_session(host=host, start=now - timedelta(days=4))
    assert study_demo.cleanup(now=now, days=2) == 1
    assert not Event.objects.filter(pk=old_demo.pk).exists()
    assert Event.objects.filter(pk__in=[recent_demo.pk, old_real.pk]).count() == 2


def test_cleanup_removes_the_demo_room_booking_with_its_session(demo_rooms):
    run()
    study_demo.cleanup(now=morning() + timedelta(days=30), days=2)
    assert not upcoming().exists()
    assert not RoomBooking.objects.exists()


def test_an_overlap_is_retried_with_another_slot(demo_rooms, monkeypatch):
    real_book_room = rooms.book_room
    tried = []

    def refuse_twice(user, room, start, n_slots, **kwargs):
        tried.append((room.pk, start))
        if len(tried) <= 2:
            raise ValidationError(rooms.SLOT_TAKEN)
        return real_book_room(user, room, start, n_slots, **kwargs)

    monkeypatch.setattr(rooms, "book_room", refuse_twice)
    result = run(target=1)
    assert len(result["created"]) == 1
    assert len(tried) == 3 and len(set(tried)) == 3


def test_a_session_is_skipped_after_five_retries(demo_rooms, monkeypatch):
    tried = []

    def always_taken(user, room, start, n_slots, **kwargs):
        tried.append(start)
        raise ValidationError(rooms.SLOT_TAKEN)

    monkeypatch.setattr(rooms, "book_room", always_taken)
    now = morning().replace(hour=22)  # nothing left today, so only tomorrow is tried
    result = run(now, target=1)
    assert result["skipped"] == 1 and result["created"] == []
    assert len(tried) == 6


def test_a_refusal_that_is_not_an_overlap_is_not_swallowed(demo_rooms, monkeypatch):
    def suspended(*args, **kwargs):
        raise ValidationError(rooms.SUSPENDED_CANNOT_BOOK)

    monkeypatch.setattr(rooms, "book_room", suspended)
    with pytest.raises(ValidationError):
        run(target=1)


def test_a_student_who_owns_a_demo_username_is_not_taken_over(demo_rooms):
    student("demo_host_1")
    with pytest.raises(study_demo.DemoAccountConflict):
        run()
    assert not upcoming().exists()


def test_seeding_sends_no_email_or_notification(demo_rooms, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        run()
    for user in User.objects.filter(username__startswith="demo_"):
        assert not user.email and not user.has_usable_password()
    assert not Notification.objects.exists()
    assert not EmailLog.objects.exists() and mail.outbox == []


def test_a_student_in_a_demo_session_hears_nothing(demo_rooms, django_capture_on_commit_callbacks):
    now = timezone.now()
    host = study_demo._demo_users("demo_host_", 1, "Demo host")[0]
    session = make_session(host=host, start=now + timedelta(minutes=20), is_demo=True)
    real = student()
    with django_capture_on_commit_callbacks(execute=True):
        events.register_for_event(user=real, event=session)
        events.send_session_reminders()
        event_emails.send_reminder_emails()
        events.cancel_event_as_system(session)
    assert not Notification.objects.exists()
    assert not EmailLog.objects.exists() and mail.outbox == []


def test_the_command_refuses_unless_enabled(settings):
    settings.DEMO_SEED_ENABLED = False
    with pytest.raises(CommandError, match="DEMO_SEED_ENABLED"):
        call_command("seed_study_demo")
    assert not User.objects.exists()


def test_a_dry_run_prints_the_plan_and_saves_nothing(settings, demo_rooms):
    settings.DEMO_SEED_ENABLED = True
    out = StringIO()
    call_command("seed_study_demo", "--dry-run", "--target", "3", stdout=out)
    assert "Would create 3 demo session(s)" in out.getvalue()
    assert not Event.objects.exists() and not User.objects.exists()
    assert not RoomBooking.objects.exists()

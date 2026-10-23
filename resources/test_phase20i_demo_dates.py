"""Phase 20i: keeping the demo's dates current. ``roll_demo_dates`` moves the seed's own past events
and showtimes forward by whole weeks (weekday and time of day kept), never a student's; the seed
now covers six weeks; ``check_seed_drift`` accepts a roll; and the first request each day rolls them
when DEMO_AUTO_ROLL is on."""

import logging
import threading
from collections import Counter
from datetime import datetime, timedelta
from io import StringIO
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.db import connection, connections
from django.test import Client
from django.utils import timezone

from resources import demo_dates, demo_middleware
from resources import seed_demo_expansion_data as data
from resources.models import Event, EventRegistration, Notification, Screening
from resources.seed_demo_data import EVENTS

pytestmark = pytest.mark.django_db
User = get_user_model()
EASTERN = ZoneInfo("America/New_York")
ROOT = Path(__file__).resolve().parent.parent
T0 = datetime(2026, 10, 19, 10, 0, tzinfo=EASTERN)  # a Monday; US daylight time ends 1 Nov


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def clock(monkeypatch):
    """``clock(moment)`` pins timezone.now (and so localtime and localdate)."""

    def set_to(moment):
        monkeypatch.setattr(timezone, "now", lambda: moment)
        return moment

    return set_to


@pytest.fixture
def seeded(clock):
    clock(T0)
    call_command("seed_demo", "--full", verbosity=0, stdout=StringIO())
    return T0


def roll(**kwargs):
    return demo_dates.roll_dates(**kwargs)


def event_times():
    return {e.pk: (e.start_time, e.end_time) for e in demo_dates.seed_events()}


def screening_times():
    return {s.pk: s.start_time for s in demo_dates.seed_screenings()}


def local(moment):
    return timezone.localtime(moment)


# --- the horizon ---------------------------------------------------------------------------------


def test_the_seed_covers_at_least_six_weeks_of_events_and_showtimes(seeded):
    newest_event = max(start for start, _end in event_times().values())
    newest_showing = max(screening_times().values())
    assert newest_event - seeded >= timedelta(days=41)
    assert newest_showing - seeded >= timedelta(days=41)
    assert data.SCREENING_DAYS == 42 and len(screening_times()) == 42 * len(data.SCREENING_HOURS)


def test_the_weekly_copies_are_distinct_events_on_the_same_weekday_and_time(seeded):
    assert data.REPEAT_EVENTS and all("(week " in row["title"] for row in data.REPEAT_EVENTS)
    titles = [row["title"] for row in data.EXTRA_EVENTS + data.REPEAT_EVENTS]
    assert len(titles) == len(set(titles))
    copy = data.REPEAT_EVENTS[0]
    first = Event.objects.get(title=copy["title"].rsplit(" (week", 1)[0], club__name=copy["club"])
    second = Event.objects.get(title=copy["title"], club__name=copy["club"])
    assert (local(second.start_time) - local(first.start_time)) == timedelta(days=7)  # wall clock
    assert local(first.start_time).weekday() == local(second.start_time).weekday()


# --- which rows are the seed's ----------------------------------------------------------------------


def test_a_students_events_are_never_seed_owned(seeded):
    club = Event.objects.filter(club__isnull=False).first().club
    student = User.objects.create_user("student-organiser")
    own = Event.objects.create(
        club=club,
        title="Student meetup",
        created_by=student,
        start_time=T0 - timedelta(days=9),
        end_time=T0 - timedelta(days=9) + timedelta(hours=1),
    )
    # The same club and title as a seed event, made by someone else: still not the seed's.
    twin_of = next(e for e in demo_dates.seed_events() if e.club_id)
    twin = Event.objects.create(
        club=twin_of.club,
        title=twin_of.title,
        created_by=student,
        start_time=T0 - timedelta(days=9),
        end_time=T0 - timedelta(days=9) + timedelta(hours=1),
    )
    owned = {e.pk for e in demo_dates.seed_events()}
    assert own.pk not in owned and twin.pk not in owned


def test_the_seeds_deliberately_past_events_are_not_seed_owned_for_rolling(seeded):
    past = [row for row in EVENTS if row["start_offset_days"] < 0]
    assert past
    owned_titles = {title for _club, title in demo_dates.seed_event_rows()}
    for row in past:
        assert row["title"] not in owned_titles


# --- rolling, across three days ----------------------------------------------------------------------


def test_after_three_days_the_stale_rows_move_by_whole_weeks_and_nothing_else(seeded, clock):
    before_events, before_shows = event_times(), screening_times()
    registrations = sorted(EventRegistration.objects.values_list("user_id", "event_id", "status"))
    notifications = sorted(Notification.objects.values_list("id", "user_id", "message"))
    now = clock(T0 + timedelta(days=3))

    moves = roll()
    after_events, after_shows = event_times(), screening_times()

    moved_events = {pk for pk in before_events if after_events[pk] != before_events[pk]}
    moved_shows = {pk for pk in before_shows if after_shows[pk] != before_shows[pk]}
    assert moved_events and moved_shows
    assert len(moves) == len(moved_events) + len(moved_shows)
    for pk in moved_events:
        old_start, old_end = before_events[pk]
        new_start, new_end = after_events[pk]
        assert old_start < now - timedelta(days=1)  # only what was more than a day past
        assert (local(new_start) - local(old_start)).days % 7 == 0
        assert (local(new_start).hour, local(new_start).minute) == (
            local(old_start).hour,
            local(old_start).minute,
        )
        assert local(new_start).weekday() == local(old_start).weekday()
        assert new_end - new_start == old_end - old_start  # same length
        assert now + timedelta(days=35) <= new_start < now + timedelta(days=42, hours=1)
    for pk in moved_shows:
        old, new = before_shows[pk], after_shows[pk]
        assert (local(new) - local(old)).days % 7 == 0 and local(new).weekday() == local(
            old
        ).weekday()
        assert (local(new).hour, local(new).minute) == (local(old).hour, local(old).minute)
    # Rows that were not stale are untouched; so are registrations and notifications.
    for pk in set(before_events) - moved_events:
        assert before_events[pk][0] >= now - timedelta(days=1)
    assert registrations == sorted(
        EventRegistration.objects.values_list("user_id", "event_id", "status")
    )
    assert notifications == sorted(Notification.objects.values_list("id", "user_id", "message"))


def test_the_roll_is_idempotent(seeded, clock):
    clock(T0 + timedelta(days=3))
    assert roll()
    assert roll() == []


def test_a_dry_run_prints_and_changes_nothing(seeded, clock):
    clock(T0 + timedelta(days=3))
    before = (event_times(), screening_times())
    out = StringIO()
    call_command("roll_demo_dates", "--dry-run", stdout=out)
    assert (event_times(), screening_times()) == before
    text = out.getvalue()
    assert "Would move" in text and "[event]" in text and "[screening]" in text
    # ...and the same run for real moves exactly what the dry run listed.
    real = StringIO()
    call_command("roll_demo_dates", stdout=real)
    assert (event_times(), screening_times()) != before
    assert [line for line in real.getvalue().splitlines() if "[" in line] == [
        line for line in text.splitlines() if "[" in line
    ]


def test_a_students_stale_event_is_left_where_it_is(seeded, clock):
    club = Event.objects.filter(club__isnull=False).first().club
    student = User.objects.create_user("student-organiser")
    old = T0 - timedelta(days=9)
    own = Event.objects.create(
        club=club,
        title="Student meetup",
        created_by=student,
        start_time=old,
        end_time=old + timedelta(hours=1),
    )
    clock(T0 + timedelta(days=3))
    roll()
    own.refresh_from_db()
    assert own.start_time == old


def test_the_seeds_deliberately_past_events_stay_past(seeded, clock):
    row = next(r for r in EVENTS if r["start_offset_days"] < 0)
    event = Event.objects.get(club__name=row["club"], title=row["title"])
    before = event.start_time
    clock(T0 + timedelta(days=10))
    roll()
    event.refresh_from_db()
    assert event.start_time == before


def test_nothing_to_roll_says_so(seeded):
    out = StringIO()
    call_command("roll_demo_dates", stdout=out)
    assert "Nothing to roll" in out.getvalue()


# --- across a week boundary and a daylight-saving change ---------------------------------------------------


def test_across_a_week_boundary_and_the_clock_change_the_time_of_day_never_moves(seeded, clock):
    wall = {
        pk: (local(s).hour, local(s).minute, local(s).weekday())
        for pk, (s, _e) in event_times().items()
    }
    show_wall = {
        pk: (local(s).hour, local(s).minute, local(s).weekday())
        for pk, s in screening_times().items()
    }
    for days in (3, 8, 15, 30):  # Monday to the Tuesday after, a fortnight on, and past 1 Nov
        now = clock(T0 + timedelta(days=days))
        roll()
        assert roll() == []
        for pk, (start, _end) in event_times().items():
            assert (local(start).hour, local(start).minute, local(start).weekday()) == wall[pk]
        for pk, start in screening_times().items():
            assert (local(start).hour, local(start).minute, local(start).weekday()) == show_wall[pk]
        # The horizon never shrinks: rolled rows land in the last week of the six, so something is
        # always scheduled at least five weeks ahead (the weekday decides the exact day).
        assert max(s for s, _e in event_times().values()) - now >= timedelta(days=35)
        assert max(screening_times().values()) - now >= timedelta(days=35)


def test_showtimes_never_double_up_and_none_are_lost(seeded, clock):
    total = Screening.objects.count()
    clock(T0 + timedelta(days=30))
    roll()
    assert Screening.objects.count() == total  # moved, never deleted
    keys = Counter((s.resource_id, s.title, s.start_time) for s in Screening.objects.all())
    assert max(keys.values()) == 1


def test_a_long_gap_is_one_roll(seeded, clock):
    clock(T0 + timedelta(days=100))
    assert roll()
    assert roll() == []


# --- check_seed_drift ---------------------------------------------------------------------------------------


def drift():
    out = StringIO()
    try:
        call_command("check_seed_drift", stdout=out)
    except CommandError:
        return True, out.getvalue()
    return False, out.getvalue()


def test_a_roll_by_whole_weeks_is_not_drift(seeded, clock):
    assert drift()[0] is False
    for days in (3, 8, 15):
        clock(T0 + timedelta(days=days))
        roll()
        failed, text = drift()
        assert not failed and "No drift found." in text, (days, text[-500:])


def test_an_event_moved_by_a_day_or_half_an_hour_is_still_drift(seeded):
    event = next(e for e in demo_dates.seed_events() if e.club_id)
    start, end = local(event.start_time), local(event.end_time)

    def move(delta):
        # Wall-clock arithmetic in campus time, like the roll's, so a clock change cannot move the hour.
        Event.objects.filter(pk=event.pk).update(start_time=start + delta, end_time=end + delta)

    move(timedelta(days=1))
    failed, text = drift()
    assert failed and f"Event '{event.title}'" in text and "start_time" in text
    move(timedelta(minutes=30))
    failed, text = drift()
    assert failed and "time of day" in text
    move(timedelta(days=14))
    assert drift()[0] is False  # a whole number of weeks is the roll, not drift


# --- the daily hook -------------------------------------------------------------------------------------------


@pytest.fixture
def counted(monkeypatch):
    calls = []

    def fake():
        calls.append(timezone.localdate())
        return []

    monkeypatch.setattr(demo_middleware, "run_daily_roll", fake)
    return calls


def test_the_hook_is_off_unless_asked(client, settings, counted):
    settings.DEMO_AUTO_ROLL = False
    client.get("/")
    assert counted == []


def test_the_first_request_each_day_rolls_once(client, settings, clock, counted):
    settings.DEMO_AUTO_ROLL = True
    clock(T0)
    for _ in range(3):
        client.get("/")
    assert len(counted) == 1  # once that day, however many requests
    clock(T0 + timedelta(days=1))
    client.get("/")
    client.get("/")
    assert len(counted) == 2  # and again the next day


def test_a_failed_roll_never_takes_the_page_down_and_is_logged(
    client, settings, monkeypatch, caplog
):
    settings.DEMO_AUTO_ROLL = True

    def boom():
        raise RuntimeError("roll exploded")

    monkeypatch.setattr(demo_middleware, "run_daily_roll", boom)
    with caplog.at_level(logging.ERROR):
        assert client.get("/").status_code == 200
    assert "The daily demo date roll failed." in caplog.text


def test_the_real_hook_rolls_on_the_first_request(client, settings, seeded, clock):
    settings.DEMO_AUTO_ROLL = True
    before = event_times()
    clock(T0 + timedelta(days=3))
    assert client.get("/").status_code == 200
    assert event_times() != before
    assert roll() == []  # it already did


@pytest.mark.django_db(transaction=True)
def test_two_workers_do_not_roll_at_once(seeded, clock):
    clock(T0 + timedelta(days=3))
    held, release, done = threading.Event(), threading.Event(), []

    def other_worker():
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_lock(%s)", [demo_middleware.ADVISORY_LOCK_KEY])
                held.set()
                release.wait(10)
                cursor.execute("SELECT pg_advisory_unlock(%s)", [demo_middleware.ADVISORY_LOCK_KEY])
        finally:
            done.append(True)
            connections.close_all()

    thread = threading.Thread(target=other_worker)
    thread.start()
    assert held.wait(10)
    before = event_times()
    assert demo_middleware.run_daily_roll() is None  # the lock is taken: skip, change nothing
    assert event_times() == before
    release.set()
    thread.join()
    assert demo_middleware.run_daily_roll()  # free again: it rolls


def test_the_settings_turn_the_roll_on_only_with_demo_mode():
    source = (ROOT / "campus_compass/settings.py").read_text("utf-8")
    assert 'DEMO_MODE = _env_bool("DEMO_MODE", default="False")' in source
    assert (
        'DEMO_AUTO_ROLL = _env_bool("DEMO_AUTO_ROLL", default="True" if DEMO_MODE else "False")'
        in source
    )
    assert "resources.demo_middleware.DemoDateRollMiddleware" in source


def test_build_sh_rolls_after_seeding():
    build = (ROOT / "build.sh").read_text("utf-8")
    assert build.index("seed_demo --full") < build.index("roll_demo_dates")
    assert Client().get("/").status_code == 200

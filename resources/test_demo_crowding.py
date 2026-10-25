"""The demo keeps its crowding, its featured events and its saved places (fix/demo-crowding-refresh).

An availability tip is live for three hours, so the tips the seed made were gone three hours after
a deploy. The seed and ``roll_demo_dates`` now put them back, and the daily hook does too when it is
on.
"""

from datetime import datetime, timedelta
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client
from django.utils import timezone

from resources import demo_dates, demo_middleware, demo_tips
from resources import seed_demo_expansion_data as data
from resources.events import visible_events_for
from resources.models import Event, Favorite, Tip

pytestmark = pytest.mark.django_db
User = get_user_model()
EASTERN = ZoneInfo("America/New_York")
ROOT = Path(__file__).resolve().parent.parent
T0 = datetime(2026, 10, 19, 10, 0, tzinfo=EASTERN)


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def clock(monkeypatch):
    def set_to(moment):
        monkeypatch.setattr(timezone, "now", lambda: moment)
        return moment

    return set_to


@pytest.fixture
def seeded(clock):
    clock(T0)
    call_command("seed_demo", "--full", verbosity=0, stdout=StringIO())
    return T0


def live_availability():
    return Tip.objects.active().filter(tip_type=Tip.TipType.AVAILABILITY).count()


def seed_tip_count():
    return len(demo_tips.seed_tip_ages())


def week_of_public_club_events(now):
    return visible_events_for(None).filter(
        club__isnull=False,
        status=Event.Status.ACTIVE,
        start_time__gte=now,
        start_time__lte=now + timedelta(days=7),
    )


# --- tips -----------------------------------------------------------------------------------------


def test_the_seeded_tips_are_live_after_seeding_and_still_live_after_the_apps_three_hours(
    seeded, clock
):
    assert live_availability() == seed_tip_count() > 50
    clock(seeded + timedelta(hours=3, minutes=5))
    assert live_availability() == seed_tip_count()


def test_without_a_roll_they_do_run_out_and_a_roll_puts_them_back(seeded, clock):
    clock(seeded + timedelta(days=3))
    assert live_availability() == 0
    out = StringIO()
    call_command("roll_demo_dates", stdout=out)
    assert live_availability() == seed_tip_count()
    assert f"{seed_tip_count()} availability tip(s)" in out.getvalue()


def test_a_second_roll_the_same_day_moves_no_tip(seeded, clock):
    clock(seeded + timedelta(days=3))
    first = StringIO()
    call_command("roll_demo_dates", stdout=first)
    assert f"{seed_tip_count()} availability tip(s)" in first.getvalue()
    assert demo_tips.refresh_tips() == []
    second = StringIO()
    call_command("roll_demo_dates", stdout=second)
    assert "Nothing to roll" in second.getvalue()


def test_tips_stay_live_through_every_day_of_a_week_of_daily_rolls(seeded, clock):
    """The roll runs on the first request of each day; whenever it has run, the day is covered."""
    for day in range(1, 8):
        first_request = seeded + timedelta(days=day, hours=-9)  # 1 a.m., the earliest in a day
        clock(first_request)
        demo_tips.refresh_tips()
        clock(first_request + timedelta(hours=23, minutes=59))
        assert live_availability() == seed_tip_count(), f"day {day}"


def test_a_dry_run_changes_no_tip(seeded, clock):
    clock(seeded + timedelta(days=3))
    before = list(Tip.objects.order_by("pk").values_list("pk", "created_at", "expires_at"))
    out = StringIO()
    call_command("roll_demo_dates", "--dry-run", stdout=out)
    assert "Would move" in out.getvalue()
    assert list(Tip.objects.order_by("pk").values_list("pk", "created_at", "expires_at")) == before


def test_reseeding_after_they_expire_makes_them_live_again(seeded, clock):
    clock(seeded + timedelta(days=3))
    assert live_availability() == 0
    call_command("seed_demo", "--full", verbosity=0, stdout=StringIO())
    assert live_availability() == seed_tip_count()


def test_a_rebased_tip_keeps_the_age_the_seed_gave_it(seeded, clock):
    clock(seeded + timedelta(days=3))
    demo_tips.refresh_tips()
    now = timezone.now()
    (user, text), age = next((k, v) for k, v in demo_tips.seed_tip_ages().items() if v > 0)
    tip = Tip.objects.get(user__username=user, text=text)
    assert tip.created_at == now - timedelta(hours=age)
    assert tip.expires_at == now + timedelta(hours=demo_tips.DEMO_TIP_HOURS)


def test_tips_the_seed_made_old_on_purpose_stay_expired(seeded, clock):
    old = [r for r in data.EXTRA_TIPS if r["tip_type"] == "availability" and r["age_hours"] > 3]
    assert old, "the seed data should keep a few old availability tips"
    clock(seeded + timedelta(days=3))
    demo_tips.refresh_tips()
    for row in old:
        tip = Tip.objects.get(user__username=row["user"], text=row["text"])
        assert tip.expires_at < timezone.now()


def test_a_students_tip_and_a_resolved_one_are_never_touched(seeded, clock):
    user, text = next(iter(demo_tips.seed_tip_ages()))
    resolved = Tip.objects.get(user__username=user, text=text)
    Tip.objects.filter(pk=resolved.pk).update(status=Tip.Status.RESOLVED)
    student = User.objects.create_user("real-student", password="x")
    mine = Tip.objects.create(
        user=student,
        resource=resolved.resource,
        availability_signal="full",
        text="Mine, written by hand.",
    )
    clock(seeded + timedelta(days=3))
    mine_before = Tip.objects.filter(pk=mine.pk).values_list("created_at", "expires_at").get()
    demo_tips.refresh_tips()
    assert Tip.objects.get(pk=resolved.pk).expires_at == resolved.expires_at
    assert Tip.objects.filter(pk=mine.pk).values_list("created_at", "expires_at").get() == (
        mine_before
    )


class FakeLock:
    """A cursor that says the advisory lock was won (SQLite has no advisory locks)."""

    def execute(self, *args):
        pass

    def fetchone(self):
        return (True,)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture
def lock_won(monkeypatch):
    monkeypatch.setattr(demo_middleware, "connection", SimpleNamespace(cursor=FakeLock))


def test_the_locked_roll_returns_what_it_moved_including_tips(seeded, clock, lock_won):
    clock(seeded + timedelta(days=3))
    moved = demo_middleware.run_daily_roll()
    assert len([m for m in moved if isinstance(m, demo_tips.TipRefresh)]) == seed_tip_count()
    assert live_availability() == seed_tip_count()


def test_the_daily_hook_does_nothing_to_tips_while_the_roll_is_off(
    settings, seeded, clock, lock_won
):
    clock(seeded + timedelta(days=3))
    settings.DEMO_AUTO_ROLL = False
    assert Client().get("/").status_code == 200
    assert live_availability() == 0


def test_the_daily_hook_revives_the_tips_on_the_first_request_when_the_roll_is_on(
    settings, seeded, clock, lock_won
):
    clock(seeded + timedelta(days=3))
    settings.DEMO_AUTO_ROLL = True
    assert Client().get("/").status_code == 200
    assert live_availability() == seed_tip_count()


def test_demo_mode_turns_the_roll_and_so_the_tips_on_by_default():
    source = (ROOT / "campus_compass" / "settings.py").read_text("utf-8")
    assert 'DEMO_AUTO_ROLL = _env_bool("DEMO_AUTO_ROLL", default="True" if DEMO_MODE' in source


# --- featured events ------------------------------------------------------------------------------


def test_the_next_seven_days_have_plenty_of_public_events_spread_over_days(seeded):
    events = week_of_public_club_events(seeded)
    assert events.count() >= 12
    assert len({timezone.localtime(e.start_time).date() for e in events}) >= 5


def test_daily_rolls_keep_that_true_for_three_months(seeded, clock):
    worst_count, fewest_days = 10_000, 10_000
    for day in range(0, 90, 2):
        now = seeded + timedelta(days=day)
        clock(now)
        demo_dates.roll_dates()
        events = week_of_public_club_events(now)
        worst_count = min(worst_count, events.count())
        fewest_days = min(
            fewest_days, len({timezone.localtime(e.start_time).date() for e in events})
        )
    assert worst_count >= 12
    assert fewest_days >= 5


# --- saved places ---------------------------------------------------------------------------------


def test_the_demo_accounts_have_saved_places_and_a_reseed_adds_none(seeded):
    saved = Favorite.objects.count()
    assert saved == sum(len(rows) for rows in data.FAVORITES.values()) > 0
    first = User.objects.get(username="test-0001")
    kinds = set(Favorite.objects.filter(user=first).values_list("target_type", flat=True))
    assert kinds == {"building", "resource", "parking"}
    call_command("seed_demo", "--full", verbosity=0, stdout=StringIO())
    assert Favorite.objects.count() == saved


def test_the_saved_page_is_not_empty_for_a_demo_account(client, seeded):
    assert client.login(username="test-0001", password="CampusCompass9!")
    page = client.get("/saved/")
    assert page.status_code == 200
    assert "Halton Reading Room" in page.content.decode()


# --- docs -----------------------------------------------------------------------------------------


def test_setup_md_documents_the_proxy_setting_and_the_demo_switches():
    setup = (ROOT / "docs" / "setup.md").read_text("utf-8")
    for name in ("TRUSTED_PROXY_HOPS", "DEMO_MODE", "DEMO_AUTO_ROLL"):
        assert f"`{name}`" in setup

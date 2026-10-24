"""The expanded demo data produces a believable, fully populated app and is idempotent."""

from datetime import timedelta
from io import StringIO
from unittest import mock

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.utils import timezone

from resources import seed_demo_expansion_data as data
from resources.models import (
    Building,
    Category,
    Club,
    ClubMembership,
    Event,
    EventRegistration,
    Notification,
    NotificationState,
    ParkingFacility,
    Report,
    Resource,
    Tip,
)
from resources.rate_limit import SUBMISSION_CAP, SUBMISSION_WINDOW
from resources.seed_demo_expansion import ExpansionSeeder

User = get_user_model()


def has_field(model, name):
    return any(f.name == name for f in model._meta.get_fields())


def snapshot():
    return {
        "users": User.objects.count(),
        "clubs": Club.objects.count(),
        "memberships": ClubMembership.objects.count(),
        "events": Event.objects.count(),
        "registrations": EventRegistration.objects.count(),
        "tips": Tip.objects.count(),
        "reports": Report.objects.count(),
        "resources": Resource.objects.count(),
        "notifications": Notification.objects.count(),
    }


def row_dump():
    """Every column of the tables a re-run could drift, so a changed value is caught and
    not only a changed row count. Event times are left out: some are anchored to the
    current hour and legitimately move when a run crosses an hour boundary. The same goes for a tip's
    ``created_at`` and ``expires_at``: each seed puts the seed's availability tips back to new."""
    return {
        "users": list(User.objects.order_by("pk").values()),
        "clubs": list(Club.objects.order_by("pk").values()),
        "tips": [
            {k: v for k, v in row.items() if k not in ("created_at", "expires_at")}
            for row in Tip.objects.order_by("pk").values()
        ],
        "reports": list(Report.objects.order_by("pk").values()),
        # The three demo-unread accounts are reset by design on every run (see
        # seed_demo._seed_notification_state and the expansion's _notifications).
        "notification_state": list(
            NotificationState.objects.exclude(user__username__in=data.UNREAD_DEMO_USERNAMES)
            .order_by("pk")
            .values()
        ),
        # Contacts are an admin-editable field: the seed fills blanks only, so a
        # re-run must not change any building or parking row (T12).
        "buildings": list(Building.objects.order_by("pk").values()),
        "parking": list(ParkingFacility.objects.order_by("pk").values()),
        "event_status": list(
            Event.objects.order_by("pk").values("pk", "title", "status", "capacity", "club_id")
        ),
    }


class SeedExpansionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", "--full", verbosity=0)
        cls.first = snapshot()
        call_command("seed_demo", "--full", verbosity=0)
        cls.second = snapshot()

    def test_second_run_creates_nothing(self):
        assert self.second == self.first

    def test_second_run_changes_no_existing_row(self):
        before = row_dump()
        call_command("seed_demo", "--full", verbosity=0)
        assert row_dump() == before

    def test_rerun_keeps_what_an_admin_or_user_changed_since(self):
        event = Event.objects.filter(
            status=Event.Status.ACTIVE, start_time__gt=timezone.now()
        ).first()
        event.status = Event.Status.CANCELLED
        event.save()
        seen = timezone.now() - timedelta(days=30)
        NotificationState.objects.filter(user__username="test-0010").update(
            notifications_seen_at=seen
        )

        call_command("seed_demo", "--full", verbosity=0)

        event.refresh_from_db()
        assert event.status == Event.Status.CANCELLED
        state = NotificationState.objects.get(user__username="test-0010")
        assert state.notifications_seen_at == seen

    def test_a_failing_section_makes_the_command_fail_and_names_it(self):
        def _reports(self):
            raise RuntimeError("reports are broken")

        errors = StringIO()
        with mock.patch.object(ExpansionSeeder, "_reports", _reports):
            with pytest.raises(CommandError, match="_reports.*reports are broken"):
                call_command("seed_demo", "--full", verbosity=0, stderr=errors)
        assert "expansion step _reports failed" in errors.getvalue()

    def test_other_sections_still_run_when_one_fails(self):
        Event.objects.all().delete()

        def _reports(self):
            raise RuntimeError("reports are broken")

        with mock.patch.object(ExpansionSeeder, "_reports", _reports):
            with pytest.raises(CommandError):
                call_command("seed_demo", "--full", verbosity=0, stderr=StringIO())
        assert Event.objects.count() >= len(data.EXTRA_EVENTS)

    def test_missing_buildings_skip_their_rows_without_crashing(self):
        stdout = StringIO()
        command = mock.Mock(stdout=stdout, stderr=StringIO())
        command.style.WARNING = command.style.ERROR = lambda text: text
        users = {u.username: u for u in User.objects.all()}

        ExpansionSeeder(command, users, buildings={}).run()

        assert "not found" in stdout.getvalue()

    def test_users_are_visibly_fictional(self):
        names = User.objects.values_list("username", flat=True)
        assert len(names) >= 40
        assert all(n.startswith("test-") for n in names)
        assert User.objects.filter(last_name="Testuser").count() >= 40

    def test_only_login_accounts_have_a_password(self):
        usable = set(
            User.objects.filter(username__startswith="test-")
            .exclude(password__startswith="!")
            .values_list("username", flat=True)
        )
        assert set(data.LOGIN_USERNAMES) <= usable
        assert len(usable) == 10

    def test_clubs_cover_the_catalog(self):
        assert Club.objects.count() >= 48
        assert Club.objects.filter(status=Club.Status.PENDING).count() == 5
        assert Club.objects.filter(status=Club.Status.APPROVED).count() >= 43

    def test_clubs_have_members_and_pending_requests(self):
        approved = Club.objects.filter(status=Club.Status.APPROVED)
        sizes = [
            ClubMembership.objects.filter(club=c, status=ClubMembership.Status.ACTIVE).count()
            for c in approved
        ]
        assert min(sizes) >= 3
        assert max(sizes) >= 20
        assert ClubMembership.objects.filter(status=ClubMembership.Status.REQUESTED).count() >= 20

    def test_every_category_has_a_club(self):
        used = set(Club.objects.values_list("category", flat=True))
        assert used >= {value for value, _ in Club.Category.choices}

    def test_events_include_every_kind(self):
        now = timezone.now()
        assert Event.objects.count() >= len(data.EXTRA_EVENTS) + len(data.EXTRA_SESSIONS)
        assert Event.objects.filter(status=Event.Status.CANCELLED).exists()
        assert Event.objects.filter(end_time__lt=now).count() >= 10
        assert Event.objects.filter(club__isnull=True, start_time__lte=now, end_time__gte=now)
        homecoming = Event.objects.filter(title__icontains="Homecoming")
        assert homecoming.count() >= 3

    def test_next_seven_days_have_many_active_clubs(self):
        now = timezone.now()
        clubs = (
            Event.objects.filter(
                club__isnull=False,
                status=Event.Status.ACTIVE,
                start_time__gte=now - timedelta(hours=12),
                start_time__lte=now + timedelta(days=7),
            )
            .values("club")
            .distinct()
            .count()
        )
        assert clubs >= 12

    def test_a_full_event_has_a_waitlist(self):
        assert EventRegistration.objects.filter(status=EventRegistration.Status.WAITLISTED).exists()
        assert EventRegistration.objects.count() >= 150

    def test_library_study_areas_exist(self):
        atkins = Resource.objects.filter(building__name="Atkins")
        assert atkins.count() >= 11
        assert atkins.filter(name__startswith="Atkins — ").count() >= 8

    def test_movie_theater_resource_exists(self):
        theater = Resource.objects.get(name="Student Union Theater")
        assert theater.building.name == "Popp Martin Student Union"
        assert theater.categories.filter(name="Entertainment").exists()
        assert Category.objects.filter(name="Entertainment").exists()

    def test_tips_are_spread_across_resources(self):
        assert Tip.objects.count() >= 60
        assert Tip.objects.values("resource").distinct().count() >= 30
        assert Tip.objects.filter(created_at__gte=timezone.now() - timedelta(hours=3)).exists()
        # Stale availability tips exist so ranking can show it ignores them. Old
        # recommendations only exist once Phase 10's typed tips land.
        assert Tip.objects.filter(created_at__lt=timezone.now() - timedelta(hours=12)).exists()

    @pytest.mark.skipif(not has_field(Tip, "tip_type"), reason="Phase 10 not merged")
    def test_every_tip_type_is_present(self):
        types = set(Tip.objects.values_list("tip_type", flat=True))
        assert types >= {"issue", "heads_up", "availability", "recommendation", "accessibility"}

    def test_reports_cover_every_status(self):
        statuses = set(Report.objects.values_list("status", flat=True))
        assert statuses >= {value for value, _ in Report.Status.choices}
        assert Report.objects.count() >= 18
        assert Report.objects.filter(created_at__lt=timezone.now() - timedelta(days=14)).exists()

    def test_every_building_has_a_contact(self):
        assert not Building.objects.filter(contact_email="").exists()
        assert not Building.objects.filter(contact_name="").exists()
        assert not Building.objects.filter(contact_phone="").exists()

    def test_every_parking_facility_has_a_contact(self):
        assert ParkingFacility.objects.exists()
        assert not ParkingFacility.objects.filter(contact_email="").exists()
        assert not ParkingFacility.objects.filter(contact_name="").exists()
        assert not ParkingFacility.objects.filter(contact_phone="").exists()

    def test_a_contact_edited_in_admin_survives_a_reseed(self):
        building = Building.objects.order_by("pk").first()
        facility = ParkingFacility.objects.order_by("pk").first()
        spare_building = Building.objects.order_by("pk").last()
        edited = {
            "contact_name": "Real Office",
            "contact_email": "real@uncc.example",
            "contact_phone": "704-555-9999",
        }
        for obj in (building, facility):
            for key, value in edited.items():
                setattr(obj, key, value)
            obj.save()
        # A contact an admin blanked entirely is filled again; an edited one is not touched.
        Building.objects.filter(pk=spare_building.pk).update(
            contact_name="", contact_email="", contact_phone=""
        )

        call_command("seed_demo", "--full", verbosity=0)

        for obj in (building, facility):
            obj.refresh_from_db()
            for key, value in edited.items():
                assert getattr(obj, key) == value
        spare_building.refresh_from_db()
        assert spare_building.contact_email != ""

    def test_a_half_filled_contact_is_not_completed_by_a_reseed(self):
        building, other = Building.objects.order_by("pk")[:2]
        facility = ParkingFacility.objects.order_by("pk").first()
        Building.objects.filter(pk=building.pk).update(
            contact_name="Real Office", contact_email="", contact_phone=""
        )
        Building.objects.filter(pk=other.pk).update(
            contact_name="  ", contact_email="real@uncc.example", contact_phone=""
        )
        ParkingFacility.objects.filter(pk=facility.pk).update(
            contact_name="", contact_email="", contact_phone="704-555-9999"
        )

        call_command("seed_demo", "--full", verbosity=0)

        building.refresh_from_db()
        assert (building.contact_name, building.contact_email, building.contact_phone) == (
            "Real Office",
            "",
            "",
        )
        other.refresh_from_db()
        assert (other.contact_name, other.contact_email, other.contact_phone) == (
            "  ",
            "real@uncc.example",
            "",
        )
        facility.refresh_from_db()
        assert (facility.contact_name, facility.contact_email, facility.contact_phone) == (
            "",
            "",
            "704-555-9999",
        )

    def test_an_all_blank_contact_including_whitespace_is_filled(self):
        building = Building.objects.order_by("pk").first()
        facility = ParkingFacility.objects.order_by("pk").first()
        Building.objects.filter(pk=building.pk).update(
            contact_name="  ", contact_email="", contact_phone="\t"
        )
        ParkingFacility.objects.filter(pk=facility.pk).update(
            contact_name="", contact_email=" ", contact_phone=""
        )

        call_command("seed_demo", "--full", verbosity=0)

        for obj in (building, facility):
            obj.refresh_from_db()
            assert obj.contact_name.strip()
            assert obj.contact_email.strip()
            assert obj.contact_phone.strip()

    def test_nobody_exceeds_the_submission_cap(self):
        since = timezone.now() - SUBMISSION_WINDOW
        for user in User.objects.filter(username__startswith="test-"):
            total = (
                Tip.objects.filter(user=user, created_at__gte=since).count()
                + Report.objects.filter(user=user, created_at__gte=since).count()
                + Club.objects.filter(submitted_by=user, created_at__gte=since).count()
            )
            assert total <= SUBMISSION_CAP

    def test_bell_shows_a_small_unread_badge_for_the_first_three_accounts(self):
        for username in data.UNREAD_DEMO_USERNAMES:
            state = NotificationState.objects.get(user__username=username)
            unread = Notification.objects.filter(
                user__username=username, created_at__gt=state.notifications_seen_at
            ).count()
            assert 1 <= unread <= 3
        quiet = NotificationState.objects.get(user__username="test-0004")
        assert not Notification.objects.filter(
            user__username="test-0004", created_at__gt=quiet.notifications_seen_at
        ).exists()


class LeanSeedTests(TestCase):
    """Plain ``seed_demo`` stays small; the existing tests count on that."""

    def test_default_seed_has_no_expansion_data(self):
        call_command("seed_demo", verbosity=0)
        assert User.objects.filter(username__startswith="test-").count() == 3
        assert Club.objects.count() == 8
        assert not Resource.objects.filter(name="Student Union Theater").exists()


# --- T16: the optional access-schedule step ----------------------------------------

_OTHER_STEPS = (
    "_users",
    "_friendships",
    "_places",
    "_contacts",
    "_clubs",
    "_club_info",
    "_tips",
    "_reports",
    "_events",
    "_registrations",
    "_screenings",
    "_quiet_system_notifications",
    "_notifications",
)


def _run_access_step_only():
    """Run ExpansionSeeder.run() with every other step stubbed out."""
    from django.core.management.base import BaseCommand

    out, err = StringIO(), StringIO()
    command = BaseCommand(stdout=out, stderr=err)
    patches = [mock.patch.object(ExpansionSeeder, name, lambda self: None) for name in _OTHER_STEPS]
    for patch in patches:
        patch.start()
    try:
        ExpansionSeeder(command, {}, {}).run()
    finally:
        for patch in patches:
            patch.stop()
    return out.getvalue(), err.getvalue()


@pytest.mark.django_db
def test_access_step_logs_a_skip_when_the_loader_is_absent(monkeypatch):
    import sys

    # None in sys.modules makes the import fail with ModuleNotFoundError named
    # "resources.access_loader", whether or not the real module exists on disk.
    monkeypatch.setitem(sys.modules, "resources.access_loader", None)
    out, _err = _run_access_step_only()
    assert "access schedule: skipped (loader not built yet)" in out


@pytest.mark.django_db
def test_access_step_calls_the_loader_once_with_the_documented_arguments(monkeypatch):
    import sys
    import types
    from datetime import date

    from resources.access_schedule_data import (
        ACCESS_SCHEDULES,
        CALENDAR_PERIODS,
        FACILITY_HOURS,
        SOURCE_RETRIEVED,
        SOURCE_URL,
    )

    calls = []
    fake = types.ModuleType("resources.access_loader")

    def load_access_schedule(**kwargs):
        calls.append(kwargs)
        return {"windows_created": 0}

    fake.load_access_schedule = load_access_schedule
    monkeypatch.setitem(sys.modules, "resources.access_loader", fake)
    _run_access_step_only()
    assert len(calls) == 1
    kwargs = calls[0]
    assert kwargs["schedules"] is ACCESS_SCHEDULES
    assert kwargs["periods"] is CALENDAR_PERIODS
    assert kwargs["source_url"] == SOURCE_URL
    assert kwargs["retrieved_on"] == date.fromisoformat(SOURCE_RETRIEVED)
    assert kwargs["facility_hours"] is FACILITY_HOURS
    assert set(kwargs) == {
        "schedules",
        "periods",
        "source_url",
        "retrieved_on",
        "facility_hours",
        "stdout",
    }


@pytest.mark.django_db
def test_a_loader_error_fails_the_command_and_names_the_step(monkeypatch):
    import sys
    import types

    fake = types.ModuleType("resources.access_loader")

    def load_access_schedule(**kwargs):
        raise RuntimeError("loader is broken")

    fake.load_access_schedule = load_access_schedule
    monkeypatch.setitem(sys.modules, "resources.access_loader", fake)
    with pytest.raises(CommandError, match="_access.*loader is broken"):
        _run_access_step_only()


@pytest.mark.django_db
def test_a_missing_import_inside_the_loader_is_not_mistaken_for_an_absent_loader():
    """The skip applies only when the loader module itself is missing. A
    ModuleNotFoundError for some other name (the loader exists but one of its own
    imports is broken) must fail the command, not be logged as a skip."""
    from resources import seed_demo_expansion

    broken = mock.Mock()
    broken.import_module.side_effect = ModuleNotFoundError(
        "No module named 'some_dependency'", name="some_dependency"
    )
    with mock.patch.object(seed_demo_expansion, "importlib", broken):
        with pytest.raises(CommandError, match="_access.*some_dependency"):
            _run_access_step_only()


@pytest.mark.django_db
def test_contact_is_filled_only_when_all_three_fields_are_blank():
    defaults = {
        "contact_name": "Demo Office",
        "contact_email": "demo@example.edu",
        "contact_phone": "704-555-0100",
    }
    half_filled = Building.objects.create(
        name="Seed Hall",
        campus_number="9",
        latitude=35.3,
        longitude=-80.7,
        building_type="academic",
        contact_name="   ",
        contact_email="real@uncc.example",
        contact_phone="",
    )
    assert ExpansionSeeder._fill_contact_if_all_blank(half_filled, defaults) == 0
    half_filled.refresh_from_db()
    assert half_filled.contact_name == "   "
    assert half_filled.contact_email == "real@uncc.example"
    assert half_filled.contact_phone == ""

    all_blank = Building.objects.create(
        name="Seed Annex",
        campus_number="10",
        latitude=35.3,
        longitude=-80.7,
        building_type="academic",
        contact_name=" ",
        contact_email="",
        contact_phone="\t",
    )
    assert ExpansionSeeder._fill_contact_if_all_blank(all_blank, defaults) == 1
    all_blank.refresh_from_db()
    assert all_blank.contact_name == "Demo Office"
    assert all_blank.contact_email == "demo@example.edu"
    assert all_blank.contact_phone == "704-555-0100"
    assert ExpansionSeeder._fill_contact_if_all_blank(all_blank, defaults) == 0

"""One cron service runs every repeating job, in order, and one failing job does not stop the rest."""

from io import StringIO
from pathlib import Path

import pytest
from django.core.management import CommandError, call_command

from resources.management.commands import run_scheduled_jobs

ROOT = Path(__file__).resolve().parent.parent
RENDER_YAML = (ROOT / "render.yaml").read_text("utf-8")


class Calls(list):
    """The job names called so far, plus the names that should raise."""

    def __init__(self):
        super().__init__()
        self.fail = set()


@pytest.fixture
def ran(monkeypatch):
    """Replace the three jobs with recorders; ``ran.fail`` names jobs that should raise."""
    calls = Calls()

    def fake(name, **kwargs):
        calls.append(name)
        if name in calls.fail:
            raise RuntimeError(f"{name} exploded")

    monkeypatch.setattr(run_scheduled_jobs, "call_command", fake)
    return calls


def run():
    out, err = StringIO(), StringIO()
    try:
        call_command("run_scheduled_jobs", stdout=out, stderr=err)
    except CommandError as error:
        return out.getvalue(), err.getvalue(), error
    return out.getvalue(), err.getvalue(), None


def test_the_jobs_run_in_the_order_parking_reminders_completion(ran):
    out, _err, error = run()
    assert ran == ["step_parking_occupancy", "send_session_reminders", "complete_past_events"]
    assert error is None
    assert "All 3 scheduled jobs ran." in out


@pytest.mark.parametrize("broken", run_scheduled_jobs.JOBS)
def test_a_failing_job_does_not_stop_the_others_and_the_run_fails(ran, broken):
    ran.fail.add(broken)
    _out, err, error = run()
    assert ran == list(run_scheduled_jobs.JOBS)  # every job still ran
    assert error is not None  # so the command exits non-zero
    assert broken in str(error) and "1 of 3" in str(error)
    assert f"[{broken}] FAILED" in err and f"{broken} exploded" in err  # the traceback is shown
    assert err.count("FAILED") == 1


def test_every_job_failing_is_reported_for_each(ran):
    ran.fail.update(run_scheduled_jobs.JOBS)
    _out, _err, error = run()
    assert ran == list(run_scheduled_jobs.JOBS)
    assert "3 of 3" in str(error)


def test_the_real_jobs_run_against_an_empty_database_and_succeed(db):
    out, err, error = run()
    assert error is None, err
    assert "Stepped occupancy" in out
    assert "Sent 0 session reminder(s)." in out
    assert "Completed 0 past-due registration(s)." in out


def test_the_real_jobs_do_their_work(db):
    from datetime import timedelta

    from django.contrib.auth import get_user_model
    from django.utils import timezone

    from resources.models import Event, EventRegistration, ParkingFacility

    user = get_user_model().objects.create_user("jobs-user", password="x")
    ParkingFacility.objects.create(
        name="Test deck",
        facility_type="deck",
        latitude=35.3,
        longitude=-80.7,
        total_spaces=100,
        occupied_spaces=10,
    )
    now = timezone.now()
    event = Event.objects.create(
        title="Ended long ago",
        start_time=now - timedelta(days=2),
        end_time=now - timedelta(days=2) + timedelta(hours=1),
        created_by=user,
    )
    EventRegistration.objects.create(event=event, user=user, status="registered")
    _out, err, error = run()
    assert error is None, err
    assert EventRegistration.objects.get(event=event, user=user).status == "completed"


# --- render.yaml ----------------------------------------------------------------------------------


def test_render_has_exactly_one_cron_and_it_runs_the_combined_command():
    assert RENDER_YAML.count("type: cron") == 1
    assert 'startCommand: "python manage.py run_scheduled_jobs"' in RENDER_YAML
    cron = RENDER_YAML[RENDER_YAML.index("type: cron") :]
    assert 'schedule: "*/10 * * * *"' in cron
    assert "startCommand" in cron and cron.count("startCommand") == 1


def test_the_old_parking_only_cron_is_gone_from_the_blueprint():
    assert "campus-compass-step-parking-occupancy" not in RENDER_YAML
    assert 'startCommand: "python manage.py step_parking_occupancy"' not in RENDER_YAML


def test_the_cron_has_what_the_commands_need_to_start():
    cron = RENDER_YAML[RENDER_YAML.index("type: cron") :]
    for key in ("DATABASE_URL", "SECRET_KEY", "DEBUG", "ALLOWED_HOSTS", "PYTHON_VERSION"):
        assert f"key: {key}" in cron, key


def test_setup_md_describes_the_scheduled_jobs_in_order():
    setup = (ROOT / "docs" / "setup.md").read_text("utf-8")
    section = setup[setup.index("## Scheduled jobs") :]
    names = ("step_parking_occupancy", "send_session_reminders", "complete_past_events")
    positions = [section.index(f"`{name}`") for name in names]
    assert positions == sorted(positions)
    assert "campus-compass-scheduled-jobs" in section and "run_scheduled_jobs" in section

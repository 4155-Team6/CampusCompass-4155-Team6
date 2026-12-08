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
    """Replace the jobs with recorders; ``ran.fail`` names jobs that should raise."""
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


def test_the_jobs_run_in_the_order_parking_reminders_room_reminders_completion(ran):
    out, _err, error = run()
    assert ran == [
        "step_parking_occupancy",
        "send_session_reminders",
        "send_room_reminders",
        "complete_past_events",
    ]
    assert error is None
    assert "All 4 scheduled jobs ran." in out


@pytest.mark.parametrize("broken", run_scheduled_jobs.JOBS)
def test_a_failing_job_does_not_stop_the_others_and_the_run_fails(ran, broken):
    ran.fail.add(broken)
    _out, err, error = run()
    assert ran == list(run_scheduled_jobs.JOBS)  # every job still ran
    assert error is not None  # so the command exits non-zero
    assert broken in str(error) and "1 of 4" in str(error)
    assert f"[{broken}] FAILED" in err and f"{broken} exploded" in err  # the traceback is shown
    assert err.count("FAILED") == 1


def test_every_job_failing_is_reported_for_each(ran):
    ran.fail.update(run_scheduled_jobs.JOBS)
    _out, _err, error = run()
    assert ran == list(run_scheduled_jobs.JOBS)
    assert "4 of 4" in str(error)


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


# --- email setup of the cron service ----------------------------------------------------------------

SECRET_KEY_VALUE = "xkeysib-do-not-print-me"


@pytest.fixture
def mail_settings(settings):
    """A cron environment that is set up for Brevo; tests then break one thing at a time."""
    settings.EMAIL_PROVIDER = "brevo"
    settings.BREVO_API_KEY = SECRET_KEY_VALUE
    settings.RESEND_API_KEY = ""
    settings.SITE_URL = "https://campus-compass.example"
    settings.EMAIL_VERIFICATION_REQUIRED = True
    return settings


def test_each_run_starts_by_saying_which_provider_and_site_it_uses(ran, mail_settings):
    out, _err, error = run()
    assert error is None
    first = out.splitlines()[0]
    assert first.startswith("Email provider: brevo; links to https://campus-compass.example;")
    assert "confirmed address required: True" in first


def test_the_provider_is_logged_for_the_console_default_too(ran, settings):
    settings.EMAIL_PROVIDER = "console"
    out, _err, error = run()
    assert error is None
    assert out.splitlines()[0].startswith("Email provider: console;")


@pytest.mark.parametrize(
    "provider, key_name", [("brevo", "BREVO_API_KEY"), ("resend", "RESEND_API_KEY")]
)
def test_a_missing_key_fails_the_run_loudly_and_skips_only_the_reminders(
    ran, mail_settings, provider, key_name
):
    mail_settings.EMAIL_PROVIDER = provider
    setattr(mail_settings, key_name, "")
    _out, err, error = run()
    assert error is not None  # a non-zero exit, so Render shows a failed run
    message = str(error)
    assert f"{key_name} is empty" in message and "own Environment tab" in message
    assert "send_session_reminders" in message and "1 of 4" in message
    assert "[send_session_reminders] SKIPPED" in err
    # The rest still ran, including the in-app room reminders, which need no mail.
    assert ran == ["step_parking_occupancy", "send_room_reminders", "complete_past_events"]


def test_the_key_belonging_to_the_other_provider_does_not_count(ran, mail_settings):
    mail_settings.EMAIL_PROVIDER = "resend"  # only BREVO_API_KEY is set
    _out, _err, error = run()
    assert "RESEND_API_KEY is empty" in str(error)


def test_a_cron_without_a_site_address_fails_because_every_link_would_be_localhost(
    ran, mail_settings
):
    mail_settings.SITE_URL = "http://localhost:8000"
    _out, err, error = run()
    assert error is not None and "SITE_URL is not set" in str(error)
    assert "[send_session_reminders] SKIPPED" in err
    assert "send_session_reminders" not in ran


def test_a_complete_setup_runs_every_job_and_passes(ran, mail_settings):
    _out, err, error = run()
    assert error is None and "SKIPPED" not in err
    assert ran == list(run_scheduled_jobs.JOBS)


def test_the_console_provider_needs_no_key_and_no_site_address(ran, settings):
    settings.EMAIL_PROVIDER = "console"
    settings.BREVO_API_KEY = settings.RESEND_API_KEY = ""
    settings.SITE_URL = "http://localhost:8000"
    _out, _err, error = run()
    assert error is None
    assert ran == list(run_scheduled_jobs.JOBS)


def test_the_key_is_never_printed(ran, mail_settings):
    out, err, error = run()
    mail_settings.SITE_URL = "http://localhost:8000"  # and not in a failing run either
    out2, err2, error2 = run()
    for text in (out, err, out2, err2, str(error2)):
        assert SECRET_KEY_VALUE not in text


def test_a_failing_job_and_a_missing_key_are_both_reported(ran, mail_settings):
    mail_settings.BREVO_API_KEY = ""
    ran.fail.add("complete_past_events")
    _out, _err, error = run()
    assert "2 of 4" in str(error)
    assert "complete_past_events" in str(error) and "send_session_reminders" in str(error)


# --- render.yaml ----------------------------------------------------------------------------------


def cron_block(name):
    """The text of one cron service in render.yaml."""
    blocks = RENDER_YAML.split("- type: cron")[1:]
    return next(block for block in blocks if f"name: {name}\n" in block)


def test_render_has_one_cron_for_the_scheduled_jobs_and_it_runs_the_combined_command():
    assert RENDER_YAML.count("type: cron") == 2  # the scheduled jobs and the study demo
    assert 'startCommand: "python manage.py run_scheduled_jobs"' in RENDER_YAML
    cron = cron_block("campus-compass-scheduled-jobs")
    assert 'schedule: "*/10 * * * *"' in cron
    assert "startCommand" in cron and cron.count("startCommand") == 1


def test_the_study_demo_cron_runs_every_six_hours_and_is_switched_on_in_the_dashboard():
    cron = cron_block("campus-compass-study-demo")
    assert 'startCommand: "python manage.py seed_study_demo --target 10"' in cron
    assert 'schedule: "0 */6 * * *"' in cron
    for key in ("DATABASE_URL", "SECRET_KEY", "DEBUG", "ALLOWED_HOSTS", "PYTHON_VERSION"):
        assert f"key: {key}" in cron, key
    assert "sync: false" in cron.split("key: DEMO_SEED_ENABLED")[1].split("- key:")[0]


def test_the_old_parking_only_cron_is_gone_from_the_blueprint():
    assert "campus-compass-step-parking-occupancy" not in RENDER_YAML
    assert 'startCommand: "python manage.py step_parking_occupancy"' not in RENDER_YAML


def test_the_cron_has_what_the_commands_need_to_start():
    cron = cron_block("campus-compass-scheduled-jobs")
    for key in ("DATABASE_URL", "SECRET_KEY", "DEBUG", "ALLOWED_HOSTS", "PYTHON_VERSION"):
        assert f"key: {key}" in cron, key


def test_setup_md_describes_the_scheduled_jobs_in_order():
    setup = (ROOT / "docs" / "setup.md").read_text("utf-8")
    section = setup[setup.index("## Scheduled jobs") :]
    names = ("step_parking_occupancy", "send_session_reminders", "complete_past_events")
    positions = [section.index(f"`{name}`") for name in names]
    assert positions == sorted(positions)
    assert "campus-compass-scheduled-jobs" in section and "run_scheduled_jobs" in section


def test_the_cron_declares_the_email_environment_without_a_secret_in_the_file():
    cron = cron_block("campus-compass-scheduled-jobs")
    for key in (
        "EMAIL_PROVIDER",
        "BREVO_API_KEY",
        "RESEND_API_KEY",
        "DEFAULT_FROM_EMAIL",
        "SITE_URL",
        "SUPPORT_EMAIL",
        "EMAIL_VERIFICATION_REQUIRED",
    ):
        block = cron[cron.index(f"key: {key}\n") :].split("- key:")[0]
        assert "sync: false" in block, f"{key} must be set in the dashboard, not stored here"
        assert "value:" not in block, key
    assert "xkeysib-" not in RENDER_YAML
    background = cron[cron.index("key: EMAIL_IN_BACKGROUND") :].split("- key:")[0]
    assert 'value: "False"' in background


def test_setup_md_lists_the_cron_environment_and_the_old_service_to_delete():
    setup = (ROOT / "docs" / "setup.md").read_text("utf-8")
    section = setup[setup.index("## Scheduled jobs") :]
    assert "its own environment variables" in section
    for key in ("EMAIL_PROVIDER", "BREVO_API_KEY", "DEFAULT_FROM_EMAIL", "SITE_URL"):
        assert f"`{key}`" in section
    assert "Delete the old parking cron by hand" in section
    assert "`campus-compass-step-parking-occupancy`" in section
    assert "parking is stepped twice" in section

"""``render.yaml`` describes the scheduled job truthfully (final edge-case audit, F8).

Its comment listed three of the four jobs after ``send_room_reminders`` was added, so the file said
less than the cron command did. Every job ``run_scheduled_jobs`` runs must be named there.
"""

from pathlib import Path

from django.conf import settings

from resources.management.commands import run_scheduled_jobs

RENDER_YAML = (Path(settings.BASE_DIR) / "render.yaml").read_text()


def test_every_scheduled_job_is_named_in_the_render_yaml_comment():
    missing = [job for job in run_scheduled_jobs.JOBS if job not in RENDER_YAML]
    assert missing == [], f"render.yaml does not mention {missing}"


def test_the_cron_start_command_is_the_one_that_runs_those_jobs():
    assert 'startCommand: "python manage.py run_scheduled_jobs"' in RENDER_YAML
    assert 'schedule: "*/10 * * * *"' in RENDER_YAML

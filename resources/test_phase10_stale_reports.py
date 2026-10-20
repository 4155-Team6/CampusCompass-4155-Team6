"""Phase 10 Task 6 (Group D): open reports older than REPORT_STALE_DAYS
are flagged stale in the admin queue and never auto-closed.
"""

from datetime import timedelta
from uuid import uuid4

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from resources.models import Report
from resources.reports import REPORT_STALE_DAYS, is_stale


def _report(*, status=Report.Status.OPEN, days_ago=0, description="Hours are wrong"):
    user = get_user_model().objects.create_user(username=f"reporter-{uuid4().hex[:8]}")
    report = Report.objects.create(
        user=user,
        target_type=Report.TargetType.BUILDING,
        target_id=1,
        description=description,
        status=status,
    )
    if days_ago:
        Report.objects.filter(pk=report.pk).update(
            created_at=timezone.now() - timedelta(days=days_ago)
        )
        report.refresh_from_db()
    return report


@pytest.mark.django_db
def test_a_fresh_open_report_is_not_stale():
    assert REPORT_STALE_DAYS >= 1
    assert is_stale(_report(days_ago=0)) is False
    assert is_stale(_report(days_ago=REPORT_STALE_DAYS - 1)) is False


@pytest.mark.django_db
def test_an_open_report_at_the_threshold_is_stale():
    report = _report(days_ago=REPORT_STALE_DAYS)
    assert is_stale(report) is True
    assert report.status == Report.Status.OPEN


@pytest.mark.django_db
def test_in_progress_reports_can_go_stale_but_resolved_ones_cannot():
    assert is_stale(_report(status=Report.Status.IN_PROGRESS, days_ago=REPORT_STALE_DAYS)) is True
    assert is_stale(_report(status=Report.Status.RESOLVED, days_ago=REPORT_STALE_DAYS)) is False
    assert is_stale(_report(status=Report.Status.DISMISSED, days_ago=REPORT_STALE_DAYS)) is False


@pytest.mark.django_db
def test_stale_flag_does_not_close_or_delete_the_report():
    report = _report(days_ago=REPORT_STALE_DAYS + 3, description="Still waiting")
    assert is_stale(report) is True
    assert Report.objects.filter(pk=report.pk).exists()
    assert Report.objects.get(pk=report.pk).status == Report.Status.OPEN


@pytest.mark.django_db
def test_admin_queue_shows_stale_flag_and_keeps_the_row(admin_client):
    stale = _report(days_ago=REPORT_STALE_DAYS, description="Old open report")
    fresh = _report(days_ago=0, description="Brand new report")

    response = admin_client.get(reverse("admin:resources_report_changelist"))
    assert response.status_code == 200
    content = response.content.decode()
    assert "Old open report" in content
    assert "Brand new report" in content
    assert "Stale" in content
    assert Report.objects.get(pk=stale.pk).status == Report.Status.OPEN
    assert Report.objects.get(pk=fresh.pk).status == Report.Status.OPEN
    assert is_stale(stale) is True
    assert is_stale(fresh) is False

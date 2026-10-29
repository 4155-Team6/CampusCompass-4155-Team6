"""Regression tests for the edge-case audit (branch fix/edge-cases): each class is one fix."""

import threading

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connection

from resources import announcements as ann
from resources.models import ClubAnnouncement, ClubMembership
from resources.test_club_announcements import make_club

User = get_user_model()


def at_once(*jobs):
    """Run each callable on its own thread, released together; returns what each returned or the
    exception it raised, in order. Each thread closes its own database connection."""
    barrier, results = threading.Barrier(len(jobs)), [None] * len(jobs)

    def run(index, job):
        try:
            barrier.wait()
            results[index] = job()
        except Exception as error:  # noqa: BLE001 - the caller inspects every outcome
            results[index] = error
        finally:
            connection.close()

    threads = [threading.Thread(target=run, args=(i, job)) for i, job in enumerate(jobs)]
    [thread.start() for thread in threads]
    [thread.join() for thread in threads]
    return results


@pytest.mark.django_db(transaction=True)
class TestPinRace:
    def test_two_officers_pinning_the_last_slot_leave_three_pinned(self):
        club, people = make_club()
        vp = User.objects.create_user("vp-pin")
        ClubMembership.objects.create(
            user=vp, club=club, role=club.roles.get(rank=2), status="active"
        )
        for number in range(2):
            ann.post_announcement(
                actor=people["president"], club=club, title=f"P{number}", pinned=True
            )
        first = ann.post_announcement(actor=people["president"], club=club, title="A")
        second = ann.post_announcement(actor=people["president"], club=club, title="B")
        results = at_once(
            lambda: ann.set_pinned(actor=people["president"], announcement=first, pinned=True),
            lambda: ann.set_pinned(actor=vp, announcement=second, pinned=True),
        )
        assert ClubAnnouncement.objects.filter(club=club, pinned=True).count() == 3
        assert sum(isinstance(r, ValidationError) for r in results) == 1

    def test_two_posts_pinned_as_they_are_posted_leave_three_pinned(self):
        club, people = make_club()
        vp = User.objects.create_user("vp-post")
        ClubMembership.objects.create(
            user=vp, club=club, role=club.roles.get(rank=2), status="active"
        )
        for number in range(2):
            ann.post_announcement(
                actor=people["president"], club=club, title=f"P{number}", pinned=True
            )
        results = at_once(
            lambda: ann.post_announcement(
                actor=people["president"], club=club, title="X", pinned=True
            ),
            lambda: ann.post_announcement(actor=vp, club=club, title="Y", pinned=True),
        )
        assert ClubAnnouncement.objects.filter(club=club, pinned=True).count() == 3
        assert sum(isinstance(r, ValidationError) for r in results) == 1


@pytest.mark.django_db(transaction=True)
class TestReportRace:
    def test_reporting_a_post_from_two_tabs_at_once_makes_one_report(self):
        from resources.models import Report

        club, people = make_club()
        post = ann.post_announcement(actor=people["president"], club=club, title="T")

        def report():
            return ann.report_announcement(user=people["member"], announcement=post, reason="spam")

        results = at_once(report, report)
        assert Report.objects.filter(target_type="announcement", target_id=post.pk).count() == 1
        assert sum(isinstance(r, ValidationError) for r in results) == 1

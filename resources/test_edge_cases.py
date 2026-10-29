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


@pytest.mark.django_db
class TestNulCharacter:
    SEARCH_PAGES = [
        "/events/?q=a%00b",
        "/events/mine/?q=%00",
        "/study/?q=a%00",
        "/study/suggest/?q=%00",
        "/friends/?q=%00",
        "/clubs/?q=%00",
        "/profile/clubs/?q=%00",
        "/notifications/?q=%00",
        "/reports/new/?q=%00",
    ]

    @pytest.mark.parametrize("url", SEARCH_PAGES)
    def test_a_nul_in_a_search_box_is_a_400_not_a_500(self, client, url):
        user = User.objects.create_user("nul-user", password="pw-long-enough-1")
        client.force_login(user)
        response = client.get(url)
        assert response.status_code == 400
        assert "can't accept" in response.content.decode()

    def test_manage_searches_on_a_club_page_too(self, client):
        club, people = make_club()
        client.force_login(people["president"])
        for param in ("iq", "eq", "mq", "aq"):
            assert client.get(f"/clubs/{club.pk}/?{param}=%00").status_code == 400
        assert client.get(f"/clubs/{club.pk}/announcements/?q=%00").status_code == 400

    def test_a_nul_in_a_calendar_address_is_a_400_not_a_500(self, client):
        assert client.get("/cal/a%00b.ics").status_code == 400

    def test_ordinary_searches_still_work(self, client):
        assert client.get("/clubs/?q=chess").status_code == 200
        assert client.get("/events/?q=%25%5F%27%22%5C%F0%9F%98%80").status_code == 200

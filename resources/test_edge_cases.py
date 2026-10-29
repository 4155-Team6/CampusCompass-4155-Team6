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


# --- suspended users ------------------------------------------------------------------------------
from datetime import timedelta  # noqa: E402

from django.core.cache import cache  # noqa: E402
from django.db import connection as db_connection  # noqa: E402
from django.test.utils import CaptureQueriesContext  # noqa: E402
from django.urls import reverse  # noqa: E402
from django.utils import timezone  # noqa: E402

from resources import bans, calendar_feed, events  # noqa: E402
from resources.models import AccountBan, Event, EventRegistration  # noqa: E402


@pytest.mark.django_db
class TestSuspendedUsers:
    @pytest.fixture(autouse=True)
    def fresh_cache(self):
        cache.clear()

    def suspended_with_session(self, client, user):
        """A ban made without ``ban_user`` (so no session was ended) and a session that survived."""
        AccountBan.objects.create(user=user, banned_by=None)
        client.force_login(user)

    def session(self):
        start = timezone.now() + timedelta(days=2)
        return Event.objects.create(
            club=None, title="Open", start_time=start, end_time=start + timedelta(hours=1)
        )

    def test_officer_pages_refuse_a_suspended_president_and_sign_them_out(self, client):
        club, people = make_club()
        event = Event.objects.create(
            club=club,
            title="E",
            created_by=people["president"],
            start_time=timezone.now() + timedelta(days=2),
            end_time=timezone.now() + timedelta(days=2, hours=1),
        )
        self.suspended_with_session(client, people["president"])
        response = client.get(reverse("event_attendees", args=[event.pk]))
        assert response.status_code == 403 and "suspend" in response.content.decode().lower()
        # the session is gone, so the other officer pages now see a visitor
        for url in (
            reverse("club_announcements_manage", args=[club.pk]),
            reverse("event_edit", args=[event.pk]),
            reverse("email_settings"),
        ):
            assert client.get(url)["Location"].startswith("/accounts/login/")

    def test_a_suspended_user_cannot_register_by_a_direct_post(self, client):
        user = User.objects.create_user("s-reg", password="pw-long-enough-1")
        event = self.session()
        self.suspended_with_session(client, user)
        response = client.post(reverse("event_register", args=[event.pk]))
        assert response.status_code == 403
        assert not EventRegistration.objects.filter(user=user).exists()

    def test_the_register_service_refuses_a_suspended_user_on_its_own(self):
        user = User.objects.create_user("s-svc", password="pw-long-enough-1")
        event = self.session()
        AccountBan.objects.create(user=user, banned_by=None)
        with pytest.raises(ValidationError) as error:
            events.register_for_event(user=user, event=event)
        assert events.SUSPENDED_CANNOT_REGISTER in error.value.messages
        assert not EventRegistration.objects.filter(user=user).exists()

    def test_other_state_changing_posts_are_refused_too(self, client):
        club, people = make_club()
        user = people["outsider"]
        self.suspended_with_session(client, user)
        response = client.post(reverse("club_join", args=[club.pk]))
        assert response.status_code == 403
        assert not ClubMembership.objects.filter(user=user, club=club).exists()

    def test_a_suspended_users_calendar_feed_is_a_404(self, client):
        user = User.objects.create_user("s-feed", password="pw-long-enough-1")
        token = calendar_feed.token_for(user)
        assert client.get(reverse("calendar_feed", args=[token])).status_code == 200
        AccountBan.objects.create(user=user, banned_by=None)
        assert client.get(reverse("calendar_feed", args=[token])).status_code == 404

    def test_lifting_the_ban_restores_access_at_once(self, client):
        user = User.objects.create_user("s-lift", password="pw-long-enough-1")
        ban = AccountBan.objects.create(user=user, banned_by=None)
        assert bans.is_suspended(user)
        bans.lift_ban(ban, by=None)
        assert not bans.is_suspended(user)
        client.force_login(user)
        assert client.get(reverse("email_settings")).status_code == 200

    def test_someone_who_is_not_suspended_is_untouched(self, client):
        user = User.objects.create_user("s-fine", password="pw-long-enough-1")
        other = User.objects.create_user("s-other", password="pw-long-enough-1")
        AccountBan.objects.create(user=other, banned_by=None)
        client.force_login(user)
        assert client.get(reverse("email_settings")).status_code == 200

    def test_the_check_adds_no_query_to_a_request(self, client):
        user = User.objects.create_user("s-cost", password="pw-long-enough-1")
        client.force_login(user)
        client.get(reverse("email_settings"))  # fills the cache
        with CaptureQueriesContext(db_connection) as queries:
            client.get(reverse("email_settings"))
        assert not [q for q in queries if "resources_accountban" in q["sql"]]

    def test_a_cold_cache_costs_one_query_and_visitors_none(self, client):
        user = User.objects.create_user("s-cold", password="pw-long-enough-1")
        with CaptureQueriesContext(db_connection) as visitor:
            client.get(reverse("club_list"))
        assert not [q for q in visitor if "resources_accountban" in q["sql"]]
        client.force_login(user)
        cache.clear()
        with CaptureQueriesContext(db_connection) as signed_in:
            client.get(reverse("club_list"))
        assert len([q for q in signed_in if "resources_accountban" in q["sql"]]) == 1


# --- friends-only study sessions ------------------------------------------------------------------
from resources.models import Friendship  # noqa: E402


@pytest.mark.django_db
class TestFriendsOnlySession:
    @pytest.fixture
    def world(self):
        host = User.objects.create_user("fo-host", "fo-host@charlotte.edu", "pw-long-enough-1")
        friend = User.objects.create_user(
            "fo-friend", "fo-friend@charlotte.edu", "pw-long-enough-1"
        )
        stranger = User.objects.create_user("fo-stranger", "fo-s@charlotte.edu", "pw-long-enough-1")
        Friendship.objects.create(requester=host, addressee=friend, status="accepted")
        start = timezone.now() + timedelta(hours=5)
        event = Event.objects.create(
            club=None,
            title="SecretStudyTitle",
            created_by=host,
            visibility=Event.Visibility.FRIENDS_ONLY,
            start_time=start,
            end_time=start + timedelta(hours=2),
        )
        return host, friend, stranger, event

    def test_a_strangers_register_is_a_404_just_like_a_missing_event(self, client, world):
        _, _, stranger, event = world
        client.force_login(stranger)
        real = client.post(reverse("event_register", args=[event.pk]))
        missing = client.post(reverse("event_register", args=[event.pk + 1000]))
        assert real.status_code == missing.status_code == 404
        assert not EventRegistration.objects.filter(user=stranger).exists()

    def test_every_action_on_it_is_a_404_for_a_stranger(self, client, world):
        _, _, stranger, event = world
        client.force_login(stranger)
        for name in (
            "event_unregister",
            "event_invite_accept",
            "event_invite_decline",
            "event_cancel",
        ):
            assert client.post(reverse(name, args=[event.pk])).status_code == 404, name

    def test_a_friend_can_still_register(self, client, world):
        _, friend, _, event = world
        client.force_login(friend)
        client.post(reverse("event_register", args=[event.pk]))
        assert EventRegistration.objects.filter(user=friend, event=event).exists()

    def test_after_unfriending_it_leaves_the_calendar_feed(self, client, world):
        host, friend, _, event = world
        EventRegistration.objects.create(user=friend, event=event, status="registered")
        token = calendar_feed.token_for(friend)
        assert (
            "SecretStudyTitle"
            in client.get(reverse("calendar_feed", args=[token])).content.decode()
        )
        Friendship.objects.all().delete()
        body = client.get(reverse("calendar_feed", args=[token])).content.decode()
        assert "SecretStudyTitle" not in body

    def test_the_host_keeps_it_in_their_feed(self, client, world):
        host, _, _, _ = world
        token = calendar_feed.token_for(host)
        assert (
            "SecretStudyTitle"
            in client.get(reverse("calendar_feed", args=[token])).content.decode()
        )

    def test_club_events_keep_their_own_messages(self, client):
        club, people = make_club()
        start = timezone.now() + timedelta(days=2)
        event = Event.objects.create(
            club=club,
            title="Members",
            members_only=True,
            start_time=start,
            end_time=start + timedelta(hours=1),
        )
        client.force_login(people["outsider"])
        response = client.post(reverse("event_register", args=[event.pk]), follow=False)
        assert response.status_code == 302 and response["Location"] == reverse(
            "event_detail", args=[event.pk]
        )


# --- the calendar link is made by a POST, never by looking at the page ---------------------------
from resources.models import ProfileDetails  # noqa: E402


@pytest.mark.django_db
class TestCalendarLinkCreatedByPost:
    def test_viewing_the_settings_page_writes_nothing(self, client):
        user = User.objects.create_user("cal-get", password="pw-long-enough-1")
        client.force_login(user)
        before = list(ProfileDetails.objects.filter(user=user).values())
        page = client.get(reverse("email_settings")).content.decode()
        assert list(ProfileDetails.objects.filter(user=user).values()) == before
        assert calendar_feed.existing_token(user) is None
        assert "Create calendar link" in page and "webcal://" not in page

    def test_the_create_button_makes_it_once(self, client):
        user = User.objects.create_user("cal-post", password="pw-long-enough-1")
        client.force_login(user)
        response = client.post(reverse("calendar_link_create"), follow=True)
        token = calendar_feed.existing_token(user)
        assert token and "webcal://" in response.content.decode()
        assert "Create calendar link" not in response.content.decode()
        client.post(reverse("calendar_link_create"))
        assert calendar_feed.existing_token(user) == token  # pressing it again changes nothing

    def test_creating_needs_sign_in_and_a_post(self, client):
        assert client.post(reverse("calendar_link_create"))["Location"].startswith(
            "/accounts/login/"
        )
        user = User.objects.create_user("cal-get2", password="pw-long-enough-1")
        client.force_login(user)
        assert client.get(reverse("calendar_link_create")).status_code == 405
        assert calendar_feed.existing_token(user) is None

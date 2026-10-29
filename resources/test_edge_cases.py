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


# --- the clock-change hour -------------------------------------------------------------------------
from resources.event_forms import CLOCK_CHANGE  # noqa: E402


@pytest.mark.django_db
class TestClockChangeWording:
    def post_event(self, client, start, end):
        club, people = make_club()
        client.force_login(people["president"])
        return client.post(
            reverse("event_create", args=[club.pk]),
            {
                "title": "DST",
                "description": "",
                "event_type": Event.EventType.OTHER,
                "location_detail": "Somewhere",
                "start_time": start,
                "end_time": end,
                "waitlist_cap": 0,
            },
        )

    @pytest.mark.parametrize(
        "start,end",
        [
            ("2026-11-01T01:30", "2026-11-01T03:00"),  # clocks go back: 1:30 happens twice
            ("2027-03-14T02:30", "2027-03-14T04:00"),  # clocks go forward: 2:30 does not exist
        ],
    )
    def test_a_start_in_the_clock_change_hour_gets_plain_words(self, client, start, end):
        response = self.post_event(client, start, end)
        html = response.content.decode().replace("&#x27;", "'")
        assert response.status_code == 200
        assert CLOCK_CHANGE in html
        assert "couldn" not in html and "ambiguous" not in html
        assert not Event.objects.filter(title="DST").exists()

    def test_the_wording_is_exactly_this(self):
        assert CLOCK_CHANGE == (
            "That time doesn't exist or happens twice because the clocks change that night. "
            "Pick a different time."
        )

    def test_an_end_in_the_clock_change_hour_gets_it_too(self, client):
        response = self.post_event(client, "2026-11-01T00:30", "2026-11-01T01:30")
        assert CLOCK_CHANGE in response.content.decode().replace("&#x27;", "'")

    def test_the_study_session_form_says_the_same(self, client):
        user = User.objects.create_user("dst-study", password="pw-long-enough-1")
        client.force_login(user)
        response = client.post(
            reverse("session_create"),
            {
                "title": "Study",
                "start_time": "2026-11-01T01:30",
                "end_time": "2026-11-01T03:00",
                "meeting_mode": "in_person",
                "visibility": "open",
                "waitlist_cap": 0,
            },
        )
        assert CLOCK_CHANGE in response.content.decode().replace("&#x27;", "'")

    def test_an_ordinary_time_next_to_the_change_is_fine(self, client):
        # 14 March 2027 is when the clocks go forward; 8 March is an ordinary Monday.
        response = self.post_event(client, "2027-03-08T02:30", "2027-03-08T04:00")
        assert response.status_code == 302 and Event.objects.filter(title="DST").exists()

    def test_other_bad_input_keeps_djangos_own_message(self, client):
        response = self.post_event(client, "not a date", "2026-12-01T10:00")
        html = response.content.decode()
        assert CLOCK_CHANGE not in html.replace("&#x27;", "'") and "Enter a valid date" in html


# --- reminders: one bad send must not stop the run ------------------------------------------------
import logging  # noqa: E402
from unittest import mock  # noqa: E402

from resources import emailing, event_emails  # noqa: E402
from resources.models import EmailLog, EmailPreference  # noqa: E402


@pytest.mark.django_db
class TestReminderRun:
    @pytest.fixture(autouse=True)
    def quiet(self, settings):
        cache.clear()
        settings.EMAIL_IN_BACKGROUND = False
        settings.SITE_URL = "https://compass.example"

    def registrations(self, count=3):
        start = timezone.now() + timedelta(minutes=30)
        event = Event.objects.create(
            club=None, title="Soon", start_time=start, end_time=start + timedelta(hours=1)
        )
        rows = []
        for number in range(count):
            user = User.objects.create_user(
                f"rem{number}", f"rem{number}@charlotte.edu", "pw-long-enough-1"
            )
            rows.append(
                EventRegistration.objects.create(user=user, event=event, status="registered")
            )
        return rows

    def claimed(self, row):
        return EventRegistration.objects.get(pk=row.pk).hour_reminder_emailed_at is not None

    def sent_to(self):
        return sorted(
            EmailLog.objects.filter(kind="reminder_hour", status="sent").values_list(
                "to", flat=True
            )
        )

    def test_one_exception_does_not_stop_the_others_and_that_one_is_retried(self, caplog):
        rows = self.registrations()
        real = event_emails._send_reminder

        def flaky(registration, kind, now):
            if registration.pk == rows[1].pk:
                raise RuntimeError("template broke")
            return real(registration, kind, now)

        with mock.patch.object(event_emails, "_send_reminder", flaky):
            with caplog.at_level(logging.ERROR, logger="resources.event_emails"):
                handled = event_emails.send_reminder_emails()
        assert handled == 2
        assert self.sent_to() == ["rem0@charlotte.edu", "rem2@charlotte.edu"]
        assert not self.claimed(rows[1]) and self.claimed(rows[0]) and self.claimed(rows[2])
        assert "template broke" in caplog.text and str(rows[1].pk) in caplog.text
        # the next run (nothing broken any more) sends only the one that failed
        assert event_emails.send_reminder_emails() == 1
        assert self.sent_to() == [f"rem{n}@charlotte.edu" for n in range(3)]

    def test_a_provider_refusal_is_retried_on_the_next_run(self, settings):
        [row] = self.registrations(1)
        provider = emailing.configured_provider()
        with mock.patch.dict(emailing._SENDERS, {provider: mock.Mock(side_effect=OSError("down"))}):
            assert event_emails.send_reminder_emails() == 0
        assert not self.claimed(row)
        assert EmailLog.objects.filter(kind="reminder_hour", status="failed").count() == 1
        assert event_emails.send_reminder_emails() == 1
        assert self.claimed(row) and len(self.sent_to()) == 1
        assert event_emails.send_reminder_emails() == 0  # and not a third time

    def test_a_reminder_the_student_turned_off_is_not_retried(self):
        [row] = self.registrations(1)
        EmailPreference.objects.create(user=row.user, kind="reminder_hour", enabled=False)
        assert event_emails.send_reminder_emails() == 1
        assert self.claimed(row)
        assert event_emails.send_reminder_emails() == 0
        assert EmailLog.objects.filter(kind="reminder_hour").count() == 1

    def test_giving_the_claim_back_does_not_clobber_a_newer_claim(self):
        [row] = self.registrations(1)
        earlier = timezone.now() - timedelta(minutes=5)
        later = timezone.now()
        EventRegistration.objects.filter(pk=row.pk).update(hour_reminder_emailed_at=later)
        event_emails._give_back_claim(row, "hour_reminder_emailed_at", earlier)
        assert self.claimed(row)


@pytest.mark.django_db
class TestRescheduledEventIsRemindedAgain:
    @pytest.fixture(autouse=True)
    def quiet(self, settings):
        cache.clear()
        settings.EMAIL_IN_BACKGROUND = False
        settings.SITE_URL = "https://compass.example"

    def reminded(self):
        user = User.objects.create_user("moved", "moved@charlotte.edu", "pw-long-enough-1")
        start = timezone.now() + timedelta(minutes=30)
        event = Event.objects.create(
            club=None, title="Moves", start_time=start, end_time=start + timedelta(hours=1)
        )
        row = EventRegistration.objects.create(user=user, event=event, status="registered")
        assert event_emails.send_reminder_emails() == 1
        row.refresh_from_db()
        assert row.hour_reminder_emailed_at is not None
        return event, row

    def move(self, event, hours=48):
        event = Event.objects.get(pk=event.pk)  # a fresh read, as a view or the admin would have
        event.start_time = timezone.now() + timedelta(hours=hours)
        event.end_time = event.start_time + timedelta(hours=1)
        event.save()

    def test_moving_the_start_clears_the_marks_and_it_is_reminded_for_the_new_time(self):
        event, row = self.reminded()
        self.move(event, hours=48)
        row.refresh_from_db()
        assert row.hour_reminder_emailed_at is None and row.day_reminder_emailed_at is None
        later = timezone.now() + timedelta(hours=47, minutes=30)
        assert (
            event_emails.send_reminder_emails(now=later) == 1
        )  # the hour reminder, for the new time
        assert EmailLog.objects.filter(kind="reminder_hour", status="sent").count() == 2

    def test_the_day_before_mark_is_cleared_too(self):
        event, row = self.reminded()
        EventRegistration.objects.filter(pk=row.pk).update(day_reminder_emailed_at=timezone.now())
        self.move(event)
        row.refresh_from_db()
        assert row.day_reminder_emailed_at is None

    def test_moving_one_event_leaves_other_events_marks_alone(self):
        event, row = self.reminded()
        start = timezone.now() + timedelta(hours=40)
        other = Event.objects.create(
            club=None, title="Other", start_time=start, end_time=start + timedelta(hours=1)
        )
        other_row = EventRegistration.objects.create(
            user=row.user, event=other, status="registered", day_reminder_emailed_at=timezone.now()
        )
        self.move(event)
        other_row.refresh_from_db()
        assert other_row.day_reminder_emailed_at is not None

    def test_other_edits_keep_the_marks(self):
        event, row = self.reminded()
        fresh = Event.objects.get(pk=event.pk)
        fresh.title = "A new title"
        fresh.save()
        row.refresh_from_db()
        assert row.hour_reminder_emailed_at is not None

    def test_saving_twice_after_a_move_clears_only_once(self):
        event, row = self.reminded()
        fresh = Event.objects.get(pk=event.pk)
        fresh.start_time = timezone.now() + timedelta(hours=60)
        fresh.end_time = fresh.start_time + timedelta(hours=1)
        fresh.save()
        EventRegistration.objects.filter(pk=row.pk).update(hour_reminder_emailed_at=timezone.now())
        fresh.title = "Again"
        fresh.save()  # the start did not move this time
        row.refresh_from_db()
        assert row.hour_reminder_emailed_at is not None

    def test_a_new_event_and_a_deferred_start_do_no_harm(self):
        event, row = self.reminded()
        partial = Event.objects.only("title").get(pk=event.pk)
        partial.title = "Deferred"
        partial.save(update_fields=["title"])
        row.refresh_from_db()
        assert row.hour_reminder_emailed_at is not None

    def test_the_edit_page_does_it_too(self, client):
        club, people = make_club()
        start = timezone.now() + timedelta(minutes=30)
        event = Event.objects.create(
            club=club,
            title="Edit me",
            created_by=people["president"],
            start_time=start,
            end_time=start + timedelta(hours=1),
        )
        EventRegistration.objects.create(user=people["member"], event=event, status="registered")
        people["member"].email = "member-x@charlotte.edu"
        people["member"].save()
        event_emails.send_reminder_emails()
        client.force_login(people["president"])
        new_start = timezone.localtime(timezone.now() + timedelta(days=3)).replace(
            second=0, microsecond=0
        )
        response = client.post(
            reverse("event_edit", args=[event.pk]),
            {
                "title": "Edit me",
                "description": "",
                "event_type": "other",
                "location_detail": "x",
                "start_time": new_start.strftime("%Y-%m-%dT%H:%M"),
                "end_time": (new_start + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M"),
                "waitlist_cap": 0,
            },
        )
        assert response.status_code == 302
        row = EventRegistration.objects.get(event=event, user=people["member"])
        assert row.hour_reminder_emailed_at is None

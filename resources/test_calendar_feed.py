"""The calendar subscription feed: /cal/<token>.ics, its link on the settings page, and
"Make a new link"."""

import re
from datetime import UTC, datetime, timedelta
from unittest import mock

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from resources import calendar_feed
from resources.calendar_links import event_ics
from resources.models import Club, Event, EventRegistration

pytestmark = pytest.mark.django_db
User = get_user_model()
Status = EventRegistration.Status


def make_user(name="cal_user"):
    return User.objects.create_user(name, f"{name}@charlotte.edu", "pw-long-enough-1")


def make_event(title="Debate night", *, hours_ahead=72, club=None, **fields):
    start = timezone.now() + timedelta(hours=hours_ahead)
    return Event.objects.create(
        club=club,
        title=title,
        start_time=start,
        end_time=start + timedelta(hours=1),
        **fields,
    )


def register(user, event, status=Status.REGISTERED):
    return EventRegistration.objects.create(user=user, event=event, status=status)


def fetch(client, user):
    return client.get(reverse("calendar_feed", args=[calendar_feed.token_for(user)]))


def uids(body):
    return re.findall(r"^UID:(.+?)\r$", body, flags=re.M)


def test_the_feed_needs_no_sign_in_and_is_a_calendar(client):
    user = make_user()
    register(user, make_event())
    response = fetch(client, user)
    body = response.content.decode()
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/calendar")
    assert body.startswith("BEGIN:VCALENDAR\r\n") and body.endswith("END:VCALENDAR\r\n")
    assert response["Referrer-Policy"] == "no-referrer"
    assert "noindex" in response["X-Robots-Tag"]


def test_an_unknown_or_replaced_token_is_a_404(client):
    user = make_user()
    old = calendar_feed.token_for(user)
    assert client.get(reverse("calendar_feed", args=["not-a-real-token"])).status_code == 404
    calendar_feed.regenerate_token(user)
    assert client.get(reverse("calendar_feed", args=[old])).status_code == 404
    assert fetch(client, user).status_code == 200


def test_an_inactive_account_has_no_feed(client):
    user = make_user()
    token = calendar_feed.token_for(user)
    user.is_active = False
    user.save()
    assert client.get(reverse("calendar_feed", args=[token])).status_code == 404


def test_a_token_is_long_random_and_stable_until_replaced():
    first, second = make_user("a_one"), make_user("b_two")
    token = calendar_feed.token_for(first)
    assert len(token) >= 40 and token == calendar_feed.token_for(first)
    assert token != calendar_feed.token_for(second)
    assert calendar_feed.regenerate_token(first) != token


def test_it_lists_registered_and_hosted_events_only(client):
    me, other = make_user("me_user"), make_user("other_user")
    mine = make_event("Registered")
    hosted = make_event("Hosted", created_by=me)
    register(me, mine)
    register(me, make_event("Waitlisted"), Status.WAITLISTED)
    register(me, make_event("Cancelled reg"), Status.CANCELLED)
    register(me, make_event("Removed"), Status.REMOVED_BY_OFFICER)
    make_event("Not mine")
    register(other, make_event("Someone else's"))
    body = fetch(client, me).content.decode()
    assert sorted(uids(body)) == sorted(
        [f"event-{mine.pk}@campus-compass", f"event-{hosted.pk}@campus-compass"]
    )


def test_archived_and_long_past_events_are_left_out(client):
    me = make_user()
    register(me, make_event("Archived", status=Event.Status.ARCHIVED))
    register(me, make_event("Long ago", hours_ahead=-24 * 45))
    recent = make_event("Last week", hours_ahead=-24 * 7)
    register(me, recent)
    assert uids(fetch(client, me).content.decode()) == [f"event-{recent.pk}@campus-compass"]


def test_a_cancelled_event_stays_and_says_cancelled(client):
    me = make_user()
    event = make_event(status=Event.Status.CANCELLED)
    register(me, event)
    body = fetch(client, me).content.decode()
    assert "STATUS:CANCELLED" in body and "SEQUENCE:1" in body


def test_an_active_event_is_confirmed_with_sequence_zero(client):
    me = make_user()
    register(me, make_event())
    body = fetch(client, me).content.decode()
    assert "STATUS:CONFIRMED" in body and "SEQUENCE:0" in body


def test_the_uid_matches_the_one_event_download_and_does_not_change():
    event = make_event()
    first = event_ics(event, event_url="http://x/e")
    assert f"UID:event-{event.pk}@campus-compass" in first
    me = make_user()
    register(me, event)
    request = mock.Mock(build_absolute_uri=lambda path: f"http://testserver{path}")
    one = calendar_feed.feed_ics(me, request=request)
    two = calendar_feed.feed_ics(me, request=request)
    assert uids(one) == uids(two) == [f"event-{event.pk}@campus-compass"]


def test_times_are_new_york_local_with_a_timezone_block(client):
    assert settings.TIME_ZONE == calendar_feed.TIMEZONE_NAME
    me = make_user()
    # 2026-07-01 16:00 UTC is 12:00 in New York (summer time); 2026-12-01 17:00 UTC is 12:00 (winter)
    for utc_hour_day, local in [
        ((2026, 7, 1, 16), "20260701T120000"),
        ((2026, 12, 1, 17), "20261201T120000"),
    ]:
        year, month, day, hour = utc_hour_day
        start = datetime(year, month, day, hour, tzinfo=UTC)
        event = Event.objects.create(
            title=f"At {local}", start_time=start, end_time=start + timedelta(hours=1)
        )
        register(me, event)
    with mock.patch.object(calendar_feed, "KEEP_PAST_DAYS", 10_000):
        body = fetch(client, me).content.decode()
    assert "DTSTART;TZID=America/New_York:20260701T120000" in body
    assert "DTSTART;TZID=America/New_York:20261201T120000" in body
    assert "BEGIN:VTIMEZONE" in body and "TZID:America/New_York" in body
    assert "X-WR-TIMEZONE:America/New_York" in body
    assert "RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=2SU" in body
    assert "RRULE:FREQ=YEARLY;BYMONTH=11;BYDAY=1SU" in body


def test_the_settings_page_shows_the_link_and_makes_a_new_one(client):
    me = make_user()
    client.force_login(me)
    client.post(reverse("calendar_link_create"))
    token = calendar_feed.existing_token(me)
    page = client.get(reverse("email_settings")).content.decode()
    assert f"webcal://testserver/cal/{token}.ics" in page
    assert "calendar.google.com" in page and "outlook.live.com" in page
    response = client.post(reverse("calendar_link_regenerate"), follow=True)
    new = calendar_feed.token_for(me)
    assert new != token
    assert token not in response.content.decode() and new in response.content.decode()
    assert "old one no longer works" in response.content.decode()


def test_making_a_new_link_needs_sign_in_and_a_post(client):
    me = make_user()
    old = calendar_feed.token_for(me)
    assert client.post(reverse("calendar_link_regenerate")).status_code == 302
    client.force_login(me)
    assert client.get(reverse("calendar_link_regenerate")).status_code == 405
    assert calendar_feed.token_for(me) == old


def test_one_students_regenerate_does_not_touch_anothers_link(client):
    me, other = make_user("me_user"), make_user("other_user")
    other_token = calendar_feed.token_for(other)
    client.force_login(me)
    client.post(reverse("calendar_link_regenerate"))
    assert calendar_feed.token_for(other) == other_token


def test_the_page_asks_before_replacing_the_link(client):
    me = make_user()
    client.force_login(me)
    calendar_feed.token_for(me)
    page = client.get(reverse("email_settings")).content.decode()
    assert 'data-confirm="Make a new calendar link?' in page


def test_the_feed_is_one_query_set_not_one_per_event(client, django_assert_max_num_queries):
    me = make_user()
    club = Club.objects.create(name="Chess", status=Club.Status.APPROVED)
    for number in range(8):
        register(me, make_event(f"Game {number}", club=club))
    token = calendar_feed.token_for(me)
    with django_assert_max_num_queries(6):
        assert client.get(reverse("calendar_feed", args=[token])).status_code == 200

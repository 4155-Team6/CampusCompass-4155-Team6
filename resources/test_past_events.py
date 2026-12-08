"""Ended events stay on the calendar, marked as past, and nothing can be done to join them."""

from datetime import datetime, timedelta
from pathlib import Path

import pytest
from django.conf import settings as django_settings
from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages
from django.core import mail
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from resources import event_emails, events
from resources.models import EmailLog, Event, EventActivity, EventRegistration, Notification
from resources.test_phase7_events_ui import _approved_club, _event

pytestmark = pytest.mark.django_db

Status = EventRegistration.Status


def ending(minutes, title="Chess Night", **extra):
    """A club event that ends ``minutes`` from now (negative: that long ago)."""
    club, organizer = _approved_club()
    end = timezone.now() + timedelta(minutes=minutes)
    event = _event(
        club, organizer, title=title, start_time=end - timedelta(hours=1), end_time=end, **extra
    )
    return event, organizer


def student(name="pat"):
    return get_user_model().objects.create_user(name, f"{name}@charlotte.edu", "a-long-password-1")


def events_page(client, **params):
    return client.get(reverse("events"), params).content.decode()


def month_of(event):
    return timezone.localtime(event.start_time).strftime("%Y-%m")


def chip(content, event):
    """The month grid's link to ``event``."""
    grid = content[content.index('<table class="cc-cal">') : content.index("</table>")]
    start = grid.rindex("<a ", 0, grid.index(reverse("event_detail", args=[event.pk]) + '"'))
    return grid[start : grid.index("</a>", start)]


def test_an_event_that_ended_a_minute_ago_is_marked_past(client):
    event, _ = ending(-1)
    found = chip(events_page(client, view="month", month=month_of(event)), event)
    assert "cc-cal-event--past" in found and '<span class="cc-past-label">Past</span>' in found


def test_an_event_ending_a_minute_from_now_is_not_past(client):
    event, _ = ending(1)
    found = chip(events_page(client, view="month", month=month_of(event)), event)
    assert "past" not in found.lower()
    assert event.title in events_page(client, view="list")


def test_an_earlier_month_shows_its_events_and_muted_days(client):
    club, organizer = _approved_club()
    start = timezone.make_aware(datetime(2020, 3, 12, 18))
    event = _event(
        club, organizer, title="Old Meetup", start_time=start, end_time=start + timedelta(hours=1)
    )
    content = events_page(client, view="month", month="2020-03")
    assert "cc-cal-event--past" in chip(content, event)
    assert "cc-cal-past" in content


def test_a_cancelled_past_event_keeps_its_cancelled_look(client):
    event, _ = ending(-1, status=Event.Status.CANCELLED)
    found = chip(events_page(client, view="month", month=month_of(event)), event)
    assert "cc-cal-event--cancelled" in found and "past" not in found.lower()


@pytest.mark.parametrize(
    "params, in_grid, in_list",
    [({}, True, False), ({"past": "1"}, True, True), ({"past": "0"}, False, False)],
)
def test_the_past_parameter(client, params, in_grid, in_list):
    event, _ = ending(-1)
    content = events_page(client, month=month_of(event), **params)  # no view: grid and list
    url = reverse("event_detail", args=[event.pk]) + '"'
    grid = content[content.index('<table class="cc-cal">') : content.index("</table>")]
    listing = content[content.index('<div class="cc-event-list">') :]
    assert (url in grid) is in_grid
    assert (url in listing) is in_list


def test_the_toggle_is_a_plain_link_that_flips_and_keeps_the_filters(client):
    content = events_page(client, view="month", q="chess")
    assert 'href="?view=month&amp;q=chess&amp;past=0"' in content
    content = events_page(client, view="list", past="1")
    assert 'href="?view=list&amp;past=0"' in content


def test_a_student_still_sees_a_past_event_they_attended_in_my_clubs(client):
    event, _ = ending(-1)
    user = student()
    EventRegistration.objects.create(user=user, event=event, status=Status.COMPLETED)
    client.force_login(user)
    content = events_page(client, view="month", month=month_of(event), clubs="mine")
    assert "cc-cal-event--past" in chip(content, event)


def test_the_detail_page_of_a_past_event_has_the_pill_and_no_register_button(client):
    event, _ = ending(-1, description="Bring a board.")
    client.force_login(student())
    content = client.get(reverse("event_detail", args=[event.pk])).content.decode()
    assert "This event has passed" in content and "Bring a board." in content
    assert reverse("event_register", args=[event.pk]) not in content


def test_an_upcoming_event_still_offers_register(client):
    event, _ = ending(90)
    client.force_login(student())
    content = client.get(reverse("event_detail", args=[event.pk])).content.decode()
    assert "This event has passed" not in content
    assert reverse("event_register", args=[event.pk]) in content


@pytest.mark.parametrize("capacity", [None, 0])  # a seat free, or only the waitlist
def test_posting_to_register_for_a_past_event_is_refused(client, settings, capacity):
    settings.EMAIL_VERIFICATION_REQUIRED = False
    event, _ = ending(-1, capacity=capacity, waitlist_cap=5)
    client.force_login(student())
    response = client.post(reverse("event_register", args=[event.pk]))
    assert [str(m) for m in get_messages(response.wsgi_request)] == [events.EVENT_ALREADY_ENDED]
    assert not EventRegistration.objects.exists()


def test_a_past_event_cannot_be_admitted_to_or_invited_to(monkeypatch):
    monkeypatch.setattr(events, "are_friends", lambda a, b: True)
    event, organizer = ending(-1)
    with pytest.raises(ValidationError, match="already ended"):
        events.admit_past_capacity(actor=organizer, event=event, user=student())
    session = Event.objects.create(
        created_by=organizer,
        title="Old session",
        start_time=timezone.now() - timedelta(hours=2),
        end_time=timezone.now() - timedelta(minutes=1),
    )
    with pytest.raises(ValidationError, match="already ended"):
        events.invite_to_session(actor=organizer, event=session, user=student("sam"))
    assert not EventRegistration.objects.exists() and not Notification.objects.exists()


def test_nothing_is_sent_about_a_past_event(django_capture_on_commit_callbacks):
    event, organizer = ending(-1, capacity=1, waitlist_cap=5)
    going, waiting, leaving = student("going"), student("waiting"), student("leaving")
    EventRegistration.objects.create(user=going, event=event, status=Status.REGISTERED)
    EventRegistration.objects.create(
        user=waiting, event=event, status=Status.WAITLISTED, waitlist_position=1
    )
    EventRegistration.objects.create(user=leaving, event=event, status=Status.REGISTERED)
    with django_capture_on_commit_callbacks(execute=True):
        events.send_session_reminders()
        event_emails.send_reminder_emails()
        events.unregister_from_event(user=leaving, event=event)
        events.officer_remove_attendee(actor=organizer, event=event, user=going)
        events.cancel_event(actor=organizer, event=event)
    assert not Notification.objects.exists() and not EventActivity.objects.exists()
    assert not EmailLog.objects.exists() and mail.outbox == []
    assert EventRegistration.objects.get(user=waiting).status == Status.WAITLISTED


def test_no_style_hides_the_past_label():
    """Phones hide the chip's time. A "first span" selector would hide the word Past instead."""
    css = (Path(django_settings.BASE_DIR) / "static" / "css" / "site.css").read_text("utf-8")
    assert ".cc-cal-event > span:first-child" not in css

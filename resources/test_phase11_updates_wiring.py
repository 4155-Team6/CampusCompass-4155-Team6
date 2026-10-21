"""Phase 11 task 7 wiring: the bell badge and the Updates page use ``updates_for`` and
``unread_updates_count`` (resources/notifications.py), so no tip shows in either.
The backends are tested in test_phase11_updates_tips_group_a.py; this file tests
that the bell and the page really use them."""

import itertools
import re
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from resources.models import Notification, NotificationState
from resources.templatetags.notification_extras import unread_notification_count

User = get_user_model()
_counter = itertools.count(1)

_PLAIN_STATIC_STORAGE = override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
)


def make_user():
    return User.objects.create_user(username=f"wired-{next(_counter)}")


def make_note(user, type, minutes_ago, message=None):
    note = Notification.objects.create(user=user, type=type, message=message or f"{type} message")
    Notification.objects.filter(pk=note.pk).update(
        created_at=timezone.now() - timedelta(minutes=minutes_ago)
    )
    return note


# --- Phase 11 task 7: the bell -------------------------------------------------


@pytest.mark.django_db
def test_the_bell_count_ignores_tips_even_when_they_are_unread():
    user = make_user()
    make_note(user, "waitlist", 30)
    make_note(user, "tip", 20, "A tip nobody should see in the bell")
    make_note(user, "Tip", 10)
    assert unread_notification_count(user) == 1


@pytest.mark.django_db
def test_the_bell_count_only_counts_updates_newer_than_seen_at():
    user = make_user()
    make_note(user, "waitlist", 60)
    NotificationState.objects.create(
        user=user, notifications_seen_at=timezone.now() - timedelta(minutes=30)
    )
    make_note(user, "event_cancelled", 10)
    make_note(user, "tip", 5)
    assert unread_notification_count(user) == 1


@pytest.mark.django_db
def test_the_bell_count_is_zero_for_a_signed_out_visitor():
    from django.contrib.auth.models import AnonymousUser

    assert unread_notification_count(AnonymousUser()) == 0


def _bell_badge(html):
    """The number in the bell's badge, 0 when the page shows no badge."""
    match = re.search(r'<span class="cc-bell-badge">(\d+)</span>', html)
    return int(match.group(1)) if match else 0


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_the_badge_on_a_page_counts_updates_and_never_tips(client):
    user = make_user()
    NotificationState.objects.create(
        user=user, notifications_seen_at=timezone.now() - timedelta(hours=1)
    )
    make_note(user, "waitlist", 10)
    make_note(user, "event_cancelled", 5)
    make_note(user, "tip", 1, "Your tip was added.")
    client.force_login(user)
    page = reverse("profile")
    # Two Updates are unread; the unread tip must not make it three.
    assert _bell_badge(client.get(page).content.decode()) == 2


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_a_lone_unread_tip_shows_no_badge(client):
    user = make_user()
    NotificationState.objects.create(user=user, notifications_seen_at=timezone.now())
    make_note(user, "tip", 0, "Your tip was added.")
    client.force_login(user)
    html = client.get(reverse("profile")).content.decode()
    assert 'class="cc-bell"' in html  # the bell is there...
    assert _bell_badge(html) == 0  # ...with no badge


# --- Phase 11 task 7: the Updates page ----------------------------------------


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_the_updates_page_hides_tips_whatever_their_case(client):
    user = make_user()
    make_note(user, "waitlist", 10)
    make_note(user, "tip", 5, "TIP-ONE-MESSAGE")
    make_note(user, "TIP", 4, "TIP-TWO-MESSAGE")
    client.force_login(user)
    body = client.get(reverse("notifications")).content.decode()
    assert "waitlist message" in body
    assert "TIP-ONE-MESSAGE" not in body
    assert "TIP-TWO-MESSAGE" not in body


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_the_updates_page_pages_through_updates_with_tips_in_between(client):
    user = make_user()
    for i in range(25):
        make_note(user, "waitlist", 1000 - i, f"update-{i:02d}")
        make_note(user, "tip", 1000 - i, f"tip-{i:02d}")
    client.force_login(user)
    first = client.get(reverse("notifications"))
    body = first.content.decode()
    assert body.count("update-") == 20
    assert "tip-" not in body
    last_shown = Notification.objects.filter(type="waitlist").order_by("-created_at", "-id")[19]
    older = client.get(reverse("notifications") + f"?before={last_shown.pk}").content.decode()
    assert older.count("update-") == 5
    assert "tip-" not in older


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_opening_the_updates_page_clears_the_badge_but_head_does_not(client):
    user = make_user()
    make_note(user, "waitlist", 10)
    client.force_login(user)
    client.head(reverse("notifications"))
    assert not NotificationState.objects.filter(user=user).exists()
    client.get(reverse("notifications"))
    assert unread_notification_count(user) == 0

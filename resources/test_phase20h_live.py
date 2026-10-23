"""Phase 20h: toasts for Django messages and a live bell. The summary endpoint is authenticated,
excludes tips like the bell, returns the newest five Updates, and answers 304 when nothing
changed. base.html keeps the messages inline (no JavaScript) and loads the two scripts."""

from datetime import timedelta
from pathlib import Path

import pytest
from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from resources.models import Notification, NotificationState
from resources.notification_api import SUMMARY_ITEMS, summary_payload
from resources.notifications import notify

pytestmark = pytest.mark.django_db
User = get_user_model()
ROOT = Path(__file__).resolve().parent.parent
URL = "/api/notifications/summary/"


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def me(client):
    user = User.objects.create_user("bell", password="pw")
    client.force_login(user)
    return user


def get(client, **headers):
    return client.get(URL, **headers)


# --- the endpoint ----------------------------------------------------------------------------------


def test_the_url_name_and_path():
    assert reverse("notifications_summary") == URL


def test_signed_out_gets_401_json_not_a_redirect(client):
    response = get(client)
    assert response.status_code == 401 and response["Content-Type"].startswith("application/json")
    assert "error" in response.json()


def test_only_get_and_head_are_allowed(client, me):
    assert client.post(URL).status_code == 405
    assert client.head(URL).status_code == 200


def test_the_shape_unread_and_items(client, me):
    notify(user=me, type="club", message="You were added to Chess.", link_url="/clubs/1/")
    body = get(client).json()
    assert set(body) == {"unread", "items"} and body["unread"] == 1
    (item,) = body["items"]
    assert set(item) == {"id", "text", "link", "time"}
    assert item["text"] == "You were added to Chess." and item["link"] == "/clubs/1/"
    assert item["time"].startswith("20") and "T" in item["time"]


def test_tips_are_excluded_from_the_count_and_the_items(client, me):
    Notification.objects.create(user=me, type="tip", message="Legacy tip row")
    notify(user=me, type="club", message="Real update")
    body = get(client).json()
    assert body["unread"] == 1
    assert [i["text"] for i in body["items"]] == ["Real update"]


def test_the_newest_five_come_first(client, me):
    for n in range(8):
        notify(user=me, type="club", message=f"n{n}")
    body = get(client).json()
    assert len(body["items"]) == SUMMARY_ITEMS == 5
    assert [i["text"] for i in body["items"]] == ["n7", "n6", "n5", "n4", "n3"]
    assert body["unread"] == 8


def test_the_count_follows_the_bells_seen_at(client, me):
    notify(user=me, type="club", message="old")
    NotificationState.objects.create(
        user=me, notifications_seen_at=timezone.now() + timedelta(seconds=5)
    )
    assert get(client).json()["unread"] == 0
    NotificationState.objects.filter(user=me).update(
        notifications_seen_at=timezone.now() - timedelta(hours=1)
    )
    assert get(client).json()["unread"] == 1


def test_only_my_notifications_are_returned(client, me):
    other = User.objects.create_user("other")
    notify(user=other, type="club", message="not yours")
    assert get(client).json() == {"unread": 0, "items": []}


def test_a_link_that_is_not_a_same_site_path_is_blanked(client, me):
    for bad in ("javascript:alert(1)", "https://evil.example/x", "//evil.example/x"):
        Notification.objects.create(user=me, type="club", message="m", link_url=bad)
    assert {i["link"] for i in get(client).json()["items"]} == {""}


def test_it_does_not_write_the_seen_state(client, me):
    notify(user=me, type="club", message="x")
    get(client)
    assert not NotificationState.objects.filter(user=me).exists()


# --- ETag --------------------------------------------------------------------------------------------


def test_the_reply_has_a_strong_etag_and_private_no_cache(client, me):
    response = get(client)
    assert response["ETag"].startswith('"') and not response["ETag"].startswith("W/")
    assert response["Cache-Control"] == "private, no-cache" and response["Vary"] == "Cookie"


def test_a_matching_if_none_match_is_a_304_with_no_body(client, me):
    notify(user=me, type="club", message="x")
    etag = get(client)["ETag"]
    again = get(client, HTTP_IF_NONE_MATCH=etag)
    assert again.status_code == 304 and again.content == b"" and again["ETag"] == etag


@pytest.mark.parametrize("wrap", ["W/{}", '"nope", {}', "*"])
def test_if_none_match_accepts_weak_lists_and_star(client, me, wrap):
    etag = get(client)["ETag"]
    header = wrap.format(etag) if "{}" in wrap else wrap
    assert get(client, HTTP_IF_NONE_MATCH=header).status_code == 304


def test_a_change_gives_a_new_etag_and_a_200(client, me):
    first = get(client)["ETag"]
    notify(user=me, type="club", message="new")
    second = get(client, HTTP_IF_NONE_MATCH=first)
    assert second.status_code == 200 and second["ETag"] != first
    assert second.json()["unread"] == 1


def test_opening_the_bell_page_changes_the_etag(client, me):
    notify(user=me, type="club", message="x")
    before = get(client)["ETag"]
    client.get(reverse("notifications"))  # resets seen-at
    after = get(client)
    assert after.json()["unread"] == 0 and after["ETag"] != before


def test_a_stale_etag_gets_the_full_body(client, me):
    assert get(client, HTTP_IF_NONE_MATCH='"stale"').status_code == 200


def test_the_poll_is_a_few_constant_queries(client, me):
    """Session, user, seen-state, count and the five items: five, however many notifications."""
    notify(user=me, type="club", message="one")
    with CaptureQueriesContext(connection) as few:
        get(client)
    for n in range(30):
        notify(user=me, type="club", message=f"n{n}")
    with CaptureQueriesContext(connection) as many:
        get(client)
    assert len(many) == len(few) <= 5
    assert summary_payload(me)["unread"] == 31


# --- base.html: messages stay inline, scripts are loaded ------------------------------------------


def test_a_real_flashed_message_renders_inline_with_its_text_unchanged(client, me):
    from decimal import Decimal

    from resources.models import Building, Tip
    from resources.tips import TIP_ALREADY_RESOLVED

    building = Building.objects.create(
        name="Toasthall", campus_number="1", latitude=Decimal("35.3"), longitude=Decimal("-80.7")
    )
    tip = Tip.objects.create(
        user=User.objects.create_user("auth"),
        building=building,
        tip_type="issue",
        text="x",
        status=Tip.Status.RESOLVED,
    )
    response = client.post(reverse("tip_vote", args=[tip.pk]), {"kind": "confirm"}, follow=True)
    html = response.content.decode()
    assert '<ul class="messages" data-toasts>' in html
    assert f'<li class="error">{TIP_ALREADY_RESOLVED}</li>' in html  # as before, unchanged


def test_the_markup_keeps_the_message_list_and_the_text(client, me, settings):
    from django.contrib import messages
    from django.template.loader import render_to_string
    from django.test import RequestFactory

    request = RequestFactory().get("/")
    request.user = me
    request.session = client.session
    from django.contrib.messages.storage.fallback import FallbackStorage

    request._messages = FallbackStorage(request)
    messages.success(request, "Your tip was added.")
    messages.error(request, "That tip has expired.")
    html = render_to_string("base.html", {"messages": get_messages(request)}, request=request)
    assert '<ul class="messages" data-toasts>' in html
    assert '<li class="success">Your tip was added.</li>' in html
    assert '<li class="error">That tip has expired.</li>' in html


def test_signed_in_pages_load_both_scripts_and_the_bell_knows_its_url(client, me):
    html = client.get(reverse("profile")).content.decode()
    assert "resources/toasts.js" in html and "resources/notify-live.js" in html
    assert f'data-summary-url="{URL}"' in html


def test_signed_out_pages_load_only_the_toasts(client):
    html = client.get(reverse("login")).content.decode()
    assert "resources/toasts.js" in html and "notify-live.js" not in html
    assert "data-summary-url" not in html


# --- the scripts ---------------------------------------------------------------------------------------


def test_the_toast_script_follows_the_spec():
    code = (ROOT / "static/resources/toasts.js").read_text("utf-8")
    assert "STATUS_MS = 4000" in code and "ERROR_MS = 8000" in code
    assert '"role", isError ? "alert" : "status"' in code
    assert (
        "mouseenter" in code and "focusin" in code and "mouseleave" in code and "focusout" in code
    )
    assert "prefers-reduced-motion: reduce" in code and "Dismiss notification" in code
    assert "textContent" in code and "innerHTML" not in code
    assert "ul.messages[data-toasts]" in code and "inline.remove()" in code


def test_the_toast_css_is_bottom_on_wide_screens_top_on_phones_and_respects_reduced_motion():
    css = (ROOT / "static/css/site.css").read_text("utf-8")
    block = css[css.index("/* ---- Toasts (Phase 20h)") :]
    assert "bottom: calc(1rem" in block and "top: calc(4rem" in block
    assert "@media (max-width: 759px)" in block
    reduced = block[block.index("@media (prefers-reduced-motion: reduce)") :]
    assert "animation: none" in reduced and "transition: none" in reduced
    assert "min-height: 2.75rem" in block[block.index(".cc-toast-close {") :][:300]


def test_the_live_script_polls_every_30s_pauses_when_hidden_and_backs_off():
    code = (ROOT / "static/resources/notify-live.js").read_text("utf-8")
    assert "INTERVAL_MS = 30000" in code and "MAX_BACKOFF_MS = 300000" in code
    assert 'document.visibilityState === "hidden"' in code and "visibilitychange" in code
    assert 'window.addEventListener("focus"' in code
    assert "Math.pow(2, failures)" in code and "failures = 0" in code
    assert '"If-None-Match"' in code and "response.status === 304" in code
    assert "EventSource" not in code and "WebSocket" not in code
    assert '"New: " + item.text' in code and "textContent" in code and "innerHTML" not in code

"""Phase 20l: the error and offline pages (docs/redesign/Error-Pages.dc.html): 404, 403, 500, 429, a
timed-out form and the service worker's offline page. Plain words, the right status codes, a clear next
action, and a 500 that depends on nothing that can fail."""

import re
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.db import connection
from django.test import Client, RequestFactory
from django.test.utils import CaptureQueriesContext
from django.urls import include, path, reverse
from django.views.defaults import server_error

from resources.auth_rate_limit import _wait_text
from resources.test_phase19i_my_clubs import make_club

ROOT = Path(settings.BASE_DIR)
TEMPLATES = ROOT / "templates"
TECHNICAL = ("traceback", "exception", "stack", "csrf", "token", "forbidden", "urlconf", "django")


def boom(request):
    raise RuntimeError("secret internal detail")


def denied(request):
    raise PermissionDenied("secret reason nobody should read")


urlpatterns = [
    path("boom/", boom),
    path("denied/", denied),
    path("", include("campus_compass.urls")),
]


@pytest.fixture(autouse=True)
def fresh_rate_limit_counters():
    """The 429 test fills the failed-sign-in counter for the test client's address; leave none behind."""
    cache.clear()
    yield
    cache.clear()


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def broken(settings):
    """The real site plus a /boom/ that raises and a /denied/ that is forbidden."""
    settings.ROOT_URLCONF = __name__
    settings.DEBUG = False


def visible_words(html):
    body = html[html.index("<body") :]
    return re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", body, flags=re.S).lower()


def has_no_technical_words(html):
    words = visible_words(html)
    return [word for word in TECHNICAL if word in words]


# ---- 404 -------------------------------------------------------------------------------------


@pytest.mark.django_db
def test_a_missing_page_is_a_404_with_the_top_bar_and_a_next_action(client):
    response = client.get("/no/such/page/")
    html = response.content.decode()
    assert response.status_code == 404
    assert "We couldn't find that page" in html and 'class="cc-nav"' in html
    assert f'href="{reverse("map")}">Back to Resources</a>' in html
    assert f'href="{reverse("events")}">Search events</a>' in html
    assert "Explore" not in html and has_no_technical_words(html) == []


@pytest.mark.django_db
def test_with_debug_on_the_technical_404_is_still_shown(client, settings):
    settings.DEBUG = True
    response = client.get("/no/such/page/")
    assert response.status_code == 404 and "URLconf" in response.content.decode()


@pytest.mark.django_db
def test_a_missing_page_for_a_signed_in_student_keeps_their_nav(client):
    client.force_login(get_user_model().objects.create_user("jk", password="pw"))
    html = client.get("/no/such/page/").content.decode()
    assert 'class="cc-nav"' in html and "Back to Resources" in html


# ---- 403 -------------------------------------------------------------------------------------


@pytest.mark.django_db
def test_a_forbidden_page_is_a_403_with_one_generic_message(client, broken):
    client.force_login(get_user_model().objects.create_user("jk", password="pw"))
    response = client.get("/denied/")
    html = response.content.decode()
    assert response.status_code == 403
    assert "You don't have access to this" in html
    assert "secret reason" not in html and has_no_technical_words(html) == []
    assert f'href="{reverse("map")}">Back to Resources</a>' in html
    assert f'href="{reverse("my_clubs")}">My clubs</a>' in html


@pytest.mark.django_db
def test_the_403_for_a_visitor_offers_sign_in(client, broken):
    html = client.get("/denied/").content.decode()
    assert f'href="{reverse("login")}">Sign in</a>' in html and "My clubs" not in html


@pytest.mark.django_db
def test_a_real_refusal_in_the_app_shows_that_page(client):
    club, president = make_club("Robotics")
    outsider = get_user_model().objects.create_user("outsider", password="pw")
    client.force_login(outsider)
    response = client.get(reverse("club_transfer", args=[club.pk]))
    assert (
        response.status_code == 403 and "You don't have access to this" in response.content.decode()
    )


@pytest.mark.django_db
def test_a_form_that_timed_out_says_so_in_plain_words():
    client = Client(enforce_csrf_checks=True)
    response = client.post(reverse("login"), {"username": "x", "password": "y"})
    html = response.content.decode()
    assert response.status_code == 403 and "That page timed out" in html
    assert "nothing was saved" in html and has_no_technical_words(html) == []
    assert 'href="/map/">Back to Resources</a>' in html and 'class="bar"' in html


# ---- 500 -------------------------------------------------------------------------------------


def test_the_500_page_renders_with_no_database_no_request_and_no_context(db):
    request = RequestFactory().get("/anything/")
    with CaptureQueriesContext(connection) as queries:
        response = server_error(request)
    html = response.content.decode()
    assert response.status_code == 500 and len(queries) == 0
    assert "Something went wrong on our side" in html
    assert 'class="bar"' in html and 'href="/map/">Resources</a>' in html
    assert 'href="">Reload</a>' in html and 'href="/reports/new/">Report a problem</a>' in html


def test_the_500_template_has_no_template_tags_at_all():
    for name in ("500.html", "403_csrf.html"):
        source = (TEMPLATES / name).read_text()
        assert "{%" not in source and "{{" not in source, name
        assert "<link" not in source and "<script" not in source, name  # nothing to fetch


@pytest.mark.django_db
def test_a_view_that_crashes_gets_the_500_page_and_no_details(broken):
    client = Client(raise_request_exception=False)
    response = client.get("/boom/")
    html = response.content.decode()
    assert response.status_code == 500 and "Something went wrong on our side" in html
    assert "secret internal detail" not in html and "RuntimeError" not in html
    assert has_no_technical_words(html) == [] and "Explore" not in html


def test_the_500_page_promises_nothing_it_cannot_keep():
    html = (TEMPLATES / "500.html").read_text().lower()
    assert "we've been told" not in html and "we have been notified" not in html


def test_the_static_pages_follow_the_system_dark_setting():
    for name in ("500.html", "403_csrf.html"):
        assert "prefers-color-scheme: dark" in (TEMPLATES / name).read_text(), name


# ---- 429 -------------------------------------------------------------------------------------


@pytest.mark.parametrize("minutes,expected", [(1, "1 minute"), (10, "10 minutes")])
def test_the_wait_sentence_is_plain_and_correctly_plural(minutes, expected):
    assert f"Please wait {expected} before trying again." in _wait_text(minutes)


@pytest.mark.django_db
def test_the_429_page_keeps_its_status_and_shows_the_wait(client):
    from resources.auth_rate_limit import LOGIN_FAILURES_PER_WINDOW, LOGIN_WINDOW_SECONDS

    for _ in range(LOGIN_FAILURES_PER_WINDOW):
        client.post(reverse("login"), {"username": "nobody", "password": "wrong"})
    response = client.post(reverse("login"), {"username": "nobody", "password": "wrong"})
    html = response.content.decode()
    assert response.status_code == 429 and "Too many attempts" in html
    assert f"Please wait {LOGIN_WINDOW_SECONDS // 60} minutes before trying again." in html
    assert 'role="alert"' in html and f'href="{reverse("login")}">Back to login</a>' in html
    assert has_no_technical_words(html) == []


# ---- the offline page in the service worker --------------------------------------------------


@pytest.mark.django_db
def test_the_offline_page_is_plain_words_with_a_way_forward(client):
    js = client.get(reverse("service_worker")).content.decode()
    assert "You\\'re offline" in js and "needs a connection" in js
    assert 'href="' in js and "Try again" in js and 'href="/map/">Go to Resources' in js
    assert "status: 503" in js and "prefers-color-scheme:dark" in js
    assert "Saved places" not in js and "Explore" not in js


@pytest.mark.django_db
def test_the_worker_has_a_version_that_the_offline_page_carries(client):
    js = client.get(reverse("service_worker")).content.decode()
    version = re.search(r'var VERSION = "([^"]+)";', js).group(1)
    assert version == "2026-10-20l-offline"
    assert "sw-version" in js and "VERSION" in js.split("sw-version")[1][:80]


@pytest.mark.django_db
def test_the_worker_still_caches_nothing_and_is_never_cached(client):
    response = client.get(reverse("service_worker"))
    js = response.content.decode()
    assert response["Cache-Control"] == "no-cache"
    for call in ("caches.open", "cache.put", "addAll", "cache.add("):
        assert call not in js
    assert "skipWaiting" in js and "clients.claim" in js


# ---- the stylesheet --------------------------------------------------------------------------


def test_the_error_stylesheet_uses_tokens_and_44px_targets():
    css = (ROOT / "static/css/error-pages.css").read_text()
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", css)
    assert "min-height: 2.75rem" in css

"""Email sending (task 10): one function, three providers, a log of every attempt, per-kind choices,
a daily cap, and failures that never break the caller. The providers' HTTPS calls are replaced, so
nothing here touches the network."""

import io
import json
import urllib.error
from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.core.management.base import CommandError
from django.template import TemplateDoesNotExist
from django.urls import reverse

from resources import emailing
from resources.email_kinds import KINDS, kind_for, listed_by_group
from resources.emailing import html_to_text, send_app_email
from resources.models import EmailLog, EmailPreference

pytestmark = pytest.mark.django_db
User = get_user_model()
TEMPLATE = "email/test.html"
SECRET = "xkeysib-super-secret-value"


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def network(monkeypatch):
    """Replaces urlopen: ``network.requests`` holds what was sent; set ``network.fail`` to an
    exception to raise it instead of answering."""
    state = SimpleNamespace(requests=[], fail=None)

    class Answer:
        status = 201

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def fake(request, timeout=None):
        state.requests.append((request, timeout))
        if state.fail:
            raise state.fail
        return Answer()

    monkeypatch.setattr(emailing.urllib.request, "urlopen", fake)
    return state


def send(kind="test", to="student@charlotte.edu", **kwargs):
    return send_app_email(kind, to, "Hello", TEMPLATE, {"provider": "x"}, **kwargs)


def body_of(request):
    return json.loads(request.data)


# --- the console provider (the default) --------------------------------------------------------------


def test_the_default_provider_is_the_console_and_sends_nothing_over_the_network(settings, network):
    assert emailing.configured_provider() == "console"
    row = send()
    assert row.status == "sent" and row.provider == "console"
    assert network.requests == []
    assert len(mail.outbox) == 1


def test_a_console_email_has_a_text_part_and_an_html_part(settings):
    send()
    message = mail.outbox[0]
    assert message.to == ["student@charlotte.edu"] and message.subject == "Hello"
    assert "This is a test email from Campus Compass" in message.body
    assert message.alternatives[0][1] == "text/html"
    assert "<html" in message.alternatives[0][0]


def test_every_send_is_recorded_with_what_it_said(settings):
    row = send()
    saved = EmailLog.objects.get()
    assert saved == row
    assert (saved.kind, saved.to, saved.subject, saved.status) == (
        "test",
        "student@charlotte.edu",
        "Hello",
        "sent",
    )
    assert "If you can read it, email is set up." in saved.body and saved.error == ""
    assert len(saved.idempotency_key) == 32


def test_an_unknown_provider_name_is_a_configuration_error_not_silence(settings):
    settings.EMAIL_PROVIDER = "pigeon"
    with pytest.raises(ImproperlyConfigured):
        emailing.configured_provider()


# --- Brevo -------------------------------------------------------------------------------------------


@pytest.fixture
def brevo(settings):
    settings.EMAIL_PROVIDER = "brevo"
    settings.BREVO_API_KEY = SECRET
    settings.DEFAULT_FROM_EMAIL = "Campus Compass <hello@example.org>"


def test_brevo_gets_one_https_call_with_the_key_the_sender_and_both_bodies(brevo, network):
    row = send()
    request, timeout = network.requests[0]
    assert request.full_url == "https://api.brevo.com/v3/smtp/email"
    assert request.get_header("Api-key") == SECRET and timeout == emailing.REQUEST_TIMEOUT_SECONDS
    payload = body_of(request)
    assert payload["sender"] == {"email": "hello@example.org", "name": "Campus Compass"}
    assert payload["to"] == [{"email": "student@charlotte.edu"}] and payload["subject"] == "Hello"
    assert "<html" in payload["htmlContent"] and "email is set up" in payload["textContent"]
    assert row.status == "sent" and row.provider == "brevo" and mail.outbox == []


def test_brevo_without_a_key_fails_the_row_and_says_which_setting(brevo, settings, network):
    settings.BREVO_API_KEY = ""
    row = send()
    assert row.status == "failed" and "BREVO_API_KEY is not set" in row.error
    assert network.requests == []


# --- Resend ------------------------------------------------------------------------------------------


def test_resend_gets_a_bearer_key_and_the_idempotency_key_that_is_logged(settings, network):
    settings.EMAIL_PROVIDER = "resend"
    settings.RESEND_API_KEY = "re_secret"
    settings.DEFAULT_FROM_EMAIL = "Campus Compass <hello@example.org>"
    row = send()
    request, _ = network.requests[0]
    assert request.full_url == "https://api.resend.com/emails"
    assert request.get_header("Authorization") == "Bearer re_secret"
    assert request.get_header("Idempotency-key") == row.idempotency_key
    payload = body_of(request)
    assert payload["from"] == "Campus Compass <hello@example.org>" and payload["to"] == [
        "student@charlotte.edu"
    ]
    assert row.status == "sent" and row.provider == "resend"


# --- a failed send never breaks the caller -----------------------------------------------------------


def http_error(code, text):
    return urllib.error.HTTPError("https://x", code, "bad", {}, io.BytesIO(text.encode()))


def test_a_provider_refusal_is_recorded_not_raised(brevo, network, caplog):
    network.fail = http_error(401, '{"message":"Key not found"}')
    row = send()
    assert row.status == "failed"
    assert "Brevo answered 401" in row.error and "Key not found" in row.error
    assert "failed" in caplog.text  # and it is in the log, not swallowed


def test_an_unreachable_provider_is_recorded_not_raised(brevo, network):
    network.fail = urllib.error.URLError("name resolution failed")
    row = send()
    assert row.status == "failed" and "Could not reach Brevo" in row.error


def test_a_timeout_is_recorded_not_raised(brevo, network):
    network.fail = TimeoutError("timed out")
    assert send().status == "failed"


def test_an_api_key_never_reaches_the_row_or_the_log(brevo, network, caplog):
    network.fail = http_error(400, f"bad request for key {SECRET}")
    row = send()
    assert SECRET not in row.error and "[key hidden]" in row.error
    assert SECRET not in caplog.text


def test_a_failed_row_keeps_the_body_so_the_demo_can_still_show_it(brevo, network):
    network.fail = http_error(500, "down")
    row = send()
    assert row.status == "failed" and "email is set up" in row.body


def test_a_failure_to_even_record_is_logged_and_the_caller_carries_on(
    settings, monkeypatch, caplog
):
    def broken(**fields):
        raise RuntimeError("database is down")

    monkeypatch.setattr(emailing.EmailLog.objects, "create", broken)
    assert send() is None
    assert "Could not record" in caplog.text


def test_a_broken_template_raises_in_development_and_is_recorded_in_production(settings):
    settings.DEBUG = True
    with pytest.raises(TemplateDoesNotExist):
        send_app_email("test", "a@b.c", "Hi", "email/nope.html", {})
    settings.DEBUG = False
    row = send_app_email("test", "a@b.c", "Hi", "email/nope.html", {})
    assert row.status == "failed" and "Template error" in row.error


def test_an_unknown_kind_raises_in_development_and_is_recorded_in_production(settings):
    settings.DEBUG = True
    with pytest.raises(ValueError, match="Unknown email kind"):
        send(kind="nope")
    settings.DEBUG = False
    assert send(kind="nope").status == "failed"
    assert mail.outbox == []


# --- the student's choices and the daily cap ---------------------------------------------------------


def test_a_kind_the_student_turned_off_is_skipped_and_says_so(settings):
    user = User.objects.create_user("sam", email="sam@charlotte.edu")
    EmailPreference.objects.create(user=user, kind="registration", enabled=False)
    row = send(kind="registration", to=user.email, user=user)
    assert row.status == "skipped" and "turned this kind of email off" in row.error
    assert mail.outbox == []


def test_a_kind_that_is_on_by_default_is_sent_with_or_without_a_saved_choice(settings):
    user = User.objects.create_user("sam", email="sam@charlotte.edu")
    assert send(kind="registration", to=user.email, user=user).status == "sent"
    assert send(kind="registration", to="x@charlotte.edu").status == "sent"


def test_an_opt_in_kind_is_sent_only_to_a_student_who_opted_in(settings):
    user = User.objects.create_user("sam", email="sam@charlotte.edu")
    assert send(kind="reminder_day", to=user.email, user=user).status == "skipped"
    assert (
        send(kind="reminder_day", to="nobody@charlotte.edu").status == "skipped"
    )  # no user, no opt-in
    EmailPreference.objects.create(user=user, kind="reminder_day", enabled=True)
    assert send(kind="reminder_day", to=user.email, user=user).status == "sent"


def test_account_emails_ignore_choices_and_the_cap(settings):
    user = User.objects.create_user("sam", email="sam@charlotte.edu")
    EmailPreference.objects.create(user=user, kind="password_reset", enabled=False)
    settings.EMAIL_DAILY_CAP = 0
    assert send(kind="password_reset", to=user.email, user=user).status == "sent"


def test_optional_emails_stop_at_the_daily_cap(settings):
    settings.EMAIL_DAILY_CAP = 2
    assert [send(kind="registration").status for _ in range(3)] == ["sent", "sent", "skipped"]
    assert "daily cap of 2" in EmailLog.objects.order_by("id").last().error


def test_skipped_and_failed_rows_do_not_count_toward_the_cap(settings):
    settings.EMAIL_DAILY_CAP = 1
    user = User.objects.create_user("sam")
    EmailPreference.objects.create(user=user, kind="registration", enabled=False)
    send(kind="registration", user=user)  # skipped
    assert send(kind="registration").status == "sent"


# --- the shared layout -------------------------------------------------------------------------------


def test_html_becomes_text_with_links_spelled_out():
    html = '<p>Hi &amp; welcome</p><p><a href="https://x.test/e/1">View event</a></p><style>p{}</style>'
    assert html_to_text(html) == "Hi & welcome\n\nView event (https://x.test/e/1)"
    assert html_to_text('<a href="https://x.test">https://x.test</a>') == "https://x.test"


def test_an_optional_email_links_to_the_settings_and_an_account_email_cannot_be_turned_off(
    settings,
):
    settings.SITE_URL = "https://compass.example"
    send(kind="registration")
    send(kind="password_reset")
    optional, account = mail.outbox
    assert "Email settings (https://compass.example/profile/email/)" in optional.body
    assert "can't be turned off" in account.body and "Email settings" not in account.body


def test_a_button_is_one_link_in_the_html_and_in_the_text(settings):
    row = send_app_email(
        "test",
        "a@b.c",
        "Hi",
        "email/test.html",
        {"provider": "x", "cta_url": "https://x.test/go", "cta_label": "Go"},
    )
    assert "Go (https://x.test/go)" in row.body
    assert 'href="https://x.test/go"' in mail.outbox[0].alternatives[0][0]


# --- the settings page -------------------------------------------------------------------------------


@pytest.fixture
def me(client):
    user = User.objects.create_user("me", email="me@charlotte.edu", password="pw")
    client.force_login(user)
    return user


def test_the_settings_page_needs_a_login(client):
    response = client.get(reverse("email_settings"))
    assert response.status_code == 302 and "/accounts/login/" in response["Location"]


def test_the_settings_page_lists_the_groups_with_defaults_and_account_emails_always_on(client, me):
    html = client.get(reverse("email_settings")).content.decode()
    assert "Emails go to <strong>me@charlotte.edu</strong>" in html
    for label in (
        "Registration confirmation",
        "Reminder the day before",
        "Requests and nominations",
    ):
        assert label in html
    assert html.count("Always on") == 3 and "Test email" not in html
    assert (
        'id="kind-registration" type="checkbox" name="kinds" value="registration" checked' in html
    )
    assert 'value="reminder_day" checked' not in html  # off by default
    assert 'name="kinds" value="password_reset"' not in html  # no checkbox for an account email


def test_saving_stores_only_what_differs_from_the_defaults(client, me):
    wanted = [k.key for k in KINDS.values() if k.can_turn_off and k.default_on] + ["reminder_day"]
    wanted.remove("registration")
    response = client.post(reverse("email_settings"), {"kinds": wanted})
    assert response.status_code == 302
    stored = dict(EmailPreference.objects.filter(user=me).values_list("kind", "enabled"))
    assert stored == {"registration": False, "reminder_day": True}


def test_saving_the_defaults_again_removes_the_stored_choices(client, me):
    EmailPreference.objects.create(user=me, kind="registration", enabled=False)
    defaults = [k.key for k in KINDS.values() if k.can_turn_off and k.default_on]
    client.post(reverse("email_settings"), {"kinds": defaults})
    assert not EmailPreference.objects.filter(user=me).exists()


def test_an_account_email_cannot_be_turned_off_by_posting(client, me):
    client.post(reverse("email_settings"), {"kinds": []})
    assert not EmailPreference.objects.filter(user=me, kind="password_reset").exists()
    assert send(kind="password_reset", to=me.email, user=me).status == "sent"


def test_the_saved_choice_changes_what_is_sent(client, me):
    client.post(reverse("email_settings"), {"kinds": []})  # everything optional off
    assert send(kind="registration", to=me.email, user=me).status == "skipped"
    client.post(reverse("email_settings"), {"kinds": ["registration"]})
    assert send(kind="registration", to=me.email, user=me).status == "sent"


def test_the_profile_links_to_the_email_settings(client, me):
    assert reverse("email_settings") in client.get(reverse("profile")).content.decode()


def test_every_listed_kind_has_a_group_a_label_and_a_default():
    assert [group for group, _ in listed_by_group()] == ["Account", "Events", "Clubs"]
    assert kind_for("reminder_day").default_on is False
    with pytest.raises(ValueError):
        kind_for("nope")


# --- the Outbox --------------------------------------------------------------------------------------


def test_the_outbox_is_admin_only_and_searchable(client):
    send(kind="registration", to="findme@charlotte.edu")
    send(kind="registration", to="other@charlotte.edu")
    url = reverse("admin:resources_emaillog_changelist")
    client.force_login(User.objects.create_user("plain", password="pw"))
    assert client.get(url).status_code == 302  # not staff: sent to the admin login
    client.force_login(User.objects.create_superuser("boss", password="pw"))
    html = client.get(url, {"q": "findme"}).content.decode()
    assert "findme@charlotte.edu" in html and "other@charlotte.edu" not in html
    assert client.get(reverse("admin:resources_emaillog_add")).status_code == 403


def test_a_row_in_the_outbox_cannot_be_edited(client):
    row = send()
    client.force_login(User.objects.create_superuser("boss", password="pw"))
    page = client.get(reverse("admin:resources_emaillog_change", args=[row.pk])).content.decode()
    assert "email is set up" in page and 'name="_save"' not in page


# --- the test command --------------------------------------------------------------------------------


def test_send_test_email_reports_success_and_failure(settings, network, capsys):
    call_command("send_test_email", "me@charlotte.edu")
    assert "Sent through console to me@charlotte.edu" in capsys.readouterr().out
    settings.EMAIL_PROVIDER = "brevo"
    settings.BREVO_API_KEY = SECRET
    network.fail = http_error(401, "no")
    with pytest.raises(CommandError, match="did not work"):
        call_command("send_test_email", "me@charlotte.edu")

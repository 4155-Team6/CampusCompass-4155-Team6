"""SIGNUP_EMAIL_ALLOWED_DOMAINS (testing only): replaces the campus domains for sign-up and
"change email" alike; "*" allows any domain; unset keeps the campus list."""

import os
import subprocess
import sys

import pytest
from django.contrib.auth import get_user_model
from django.test import Client, override_settings
from django.urls import reverse

from .test_phase19h_accounts import signup_data

pytestmark = pytest.mark.django_db
User = get_user_model()

CAMPUS_ERROR = "Use your @charlotte.edu or @uncc.edu email."


def settings_domains(value):
    """``ALLOWED_EMAIL_DOMAINS`` as settings.py computes it with the variable set to ``value``
    (None = unset), read in a fresh interpreter because settings are evaluated once at import."""
    env = {k: v for k, v in os.environ.items() if k != "SIGNUP_EMAIL_ALLOWED_DOMAINS"}
    env.update(DJANGO_SETTINGS_MODULE="campus_compass.settings", SECRET_KEY="x", DEBUG="True")
    if value is not None:
        env["SIGNUP_EMAIL_ALLOWED_DOMAINS"] = value
    return subprocess.run(
        [
            sys.executable,
            "-c",
            "from django.conf import settings; print(list(settings.ALLOWED_EMAIL_DOMAINS))",
        ],
        env=env,
        capture_output=True,
        text=True,
    )


def test_unset_or_blank_keeps_the_campus_domains():
    for value in (None, "", "   "):
        assert settings_domains(value).stdout.strip() == "['charlotte.edu', 'uncc.edu']", value


def test_the_list_is_comma_separated_case_insensitive_and_trimmed():
    result = settings_domains(" UNCC.edu, Charlotte.EDU ,@gmail.com,, ")
    assert result.stdout.strip() == "['uncc.edu', 'charlotte.edu', 'gmail.com']"


def test_a_list_with_no_domains_fails_at_start_up():
    result = settings_domains(" , ")
    assert result.returncode != 0 and "SIGNUP_EMAIL_ALLOWED_DOMAINS" in result.stderr


@override_settings(ALLOWED_EMAIL_DOMAINS=("uncc.edu", "charlotte.edu", "gmail.com"))
def test_signup_accepts_a_listed_extra_domain_and_still_refuses_others(client):
    refused = client.post(reverse("signup"), signup_data(email="a@yahoo.com"))
    assert refused.status_code == 200 and not User.objects.exists()
    assert client.post(reverse("signup"), signup_data(email="A@Gmail.com")).status_code == 302


@override_settings(ALLOWED_EMAIL_DOMAINS=("*",))
def test_star_allows_any_domain_but_still_needs_an_address(client):
    assert (
        client.post(reverse("signup"), signup_data(email="a@anything.example")).status_code == 302
    )
    bad = Client().post(reverse("signup"), signup_data(username="other_one", email="no-at-sign"))
    assert bad.status_code == 200 and User.objects.count() == 1


@override_settings(ALLOWED_EMAIL_DOMAINS=("gmail.com",))
def test_change_email_uses_the_same_list(client):
    user = User.objects.create_user("mover", email="mover@gmail.com", password="pw-long-enough-1")
    client.force_login(user)
    ok = client.post(reverse("email_change"), {"email": "new@gmail.com"})
    assert ok.status_code == 200 and "new@gmail.com" in ok.content.decode()
    refused = client.post(reverse("email_change"), {"email": "new@uncc.edu"})
    assert "Use your @gmail.com email." in refused.content.decode()


def test_the_default_error_text_is_unchanged(client):
    response = client.post(reverse("signup"), signup_data(email="a@gmail.com"))
    assert CAMPUS_ERROR in response.content.decode() and not User.objects.exists()

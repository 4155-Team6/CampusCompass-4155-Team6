"""Suspending accounts (task 12, docs/redesign/Account-Banned.dc.html): the check after a correct
password, signing out open sessions, the notice email, lifting a ban, and the admin that makes them.
"""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.core import mail
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from resources import bans
from resources.models import AccountBan, EmailLog, EmailPreference, ProfileDetails

pytestmark = pytest.mark.django_db
User = get_user_model()
PASSWORD = "plum-tree-lantern-42"


@pytest.fixture(autouse=True)
def fresh_state(settings):
    cache.clear()
    settings.TRUSTED_PROXY_HOPS = 0
    settings.EMAIL_IN_BACKGROUND = False
    settings.SUPPORT_EMAIL = ""
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def admin_user():
    return User.objects.create_superuser("boss", "boss@charlotte.edu", PASSWORD)


def student(name="sam", **fields):
    return User.objects.create_user(name, f"{name}@charlotte.edu", PASSWORD, **fields)


def sign_in(client, name="sam", password=PASSWORD):
    return client.post(reverse("login"), {"username": name, "password": password})


def signed_in(client):
    return "_auth_user_id" in client.session


# --- the check after the password --------------------------------------------------------------------


def test_a_suspended_student_with_the_right_password_gets_the_suspended_page_and_no_session(
    client, admin_user
):
    user = student()
    bans.ban_user(user, by=admin_user, reason="Repeated spam in tips")
    response = sign_in(client)
    html = response.content.decode()
    assert response.status_code == 403 and not signed_in(client)
    assert "This account has been suspended" in html
    assert "You can't sign in to Campus Compass with this account right now." in html
    assert "Repeated spam in tips" in html and timezone.localdate().strftime("%Y") in html


def test_the_reason_row_is_left_out_when_the_administrator_wrote_none(client, admin_user):
    bans.ban_user(student(), by=admin_user)
    html = sign_in(client).content.decode()
    assert "This account has been suspended" in html and "Reason" not in html


def test_a_wrong_password_never_reveals_a_suspension(client, admin_user):
    bans.ban_user(student("sam"), by=admin_user, reason="Spam")
    student("kim")
    banned = sign_in(client, "sam", "wrong-password").content.decode()
    plain = Client().post(reverse("login"), {"username": "kim", "password": "wrong-password"})
    unknown = Client().post(reverse("login"), {"username": "nobody", "password": "wrong-password"})
    assert "suspended" not in banned.lower() and "Spam" not in banned
    assert plain.status_code == unknown.status_code == 200
    error = "Please enter a correct username and password"
    assert error in banned and error in plain.content.decode() and error in unknown.content.decode()


def test_the_login_page_itself_says_nothing_about_suspensions(client, admin_user):
    bans.ban_user(student(), by=admin_user)
    assert "suspended" not in client.get(reverse("login")).content.decode().lower()


def test_an_unsuspended_student_signs_in_as_usual(client, admin_user):
    bans.ban_user(student("sam"), by=admin_user)
    student("kim")
    assert sign_in(client, "kim").status_code == 302 and signed_in(client)


def test_suspended_attempts_are_not_counted_as_failed_logins(client, admin_user):
    bans.ban_user(student(), by=admin_user)
    assert [sign_in(client).status_code for _ in range(12)] == [403] * 12


def test_the_page_offers_the_support_address_when_there_is_one(client, admin_user, settings):
    bans.ban_user(student(), by=admin_user)
    plain = sign_in(client).content.decode()
    assert "mailto:" not in plain and "contact the Campus Compass team" in plain
    settings.SUPPORT_EMAIL = "help@example.edu"
    html = sign_in(Client()).content.decode()
    assert 'href="mailto:help@example.edu"' in html and "Contact support" in html


# --- starting a ban ----------------------------------------------------------------------------------


def session_count(user):
    return sum(
        1
        for s in Session.objects.all()
        if str(s.get_decoded().get("_auth_user_id")) == str(user.pk)
    )


def test_starting_a_ban_signs_the_student_out_of_every_open_session_and_only_theirs(admin_user):
    sam, kim = student("sam"), student("kim")
    phone, laptop, other = Client(), Client(), Client()
    for client, name in ((phone, "sam"), (laptop, "sam"), (other, "kim")):
        assert sign_in(client, name).status_code == 302
    assert session_count(sam) == 2
    bans.ban_user(sam, by=admin_user)
    assert session_count(sam) == 0 and session_count(kim) == 1
    assert phone.get(reverse("my_events")).status_code == 302  # sent to sign in
    assert other.get(reverse("my_events")).status_code == 200


def test_the_notice_email_says_when_and_why(admin_user):
    user = student()
    bans.ban_user(user, by=admin_user, reason="Repeated spam in tips.")
    message = mail.outbox[0]
    assert message.to == ["sam@charlotte.edu"]
    assert message.subject == "Your Campus Compass account was suspended"
    assert "An administrator suspended your account on" in message.body
    assert "Reason: Repeated spam in tips." in message.body
    assert "It can't be turned off." in message.body


def test_the_notice_leaves_the_reason_line_out_when_there_is_none(admin_user):
    bans.ban_user(student(), by=admin_user)
    assert "Reason" not in mail.outbox[0].body


def test_the_notice_names_the_support_address_when_there_is_one(admin_user, settings):
    settings.SUPPORT_EMAIL = "help@example.edu"
    bans.ban_user(student(), by=admin_user)
    assert "help@example.edu" in mail.outbox[0].body


def test_the_notice_goes_even_if_the_student_turned_emails_off_or_never_confirmed(admin_user):
    user = student()
    ProfileDetails.objects.filter(user=user).update(email_verified=False)
    EmailPreference.objects.create(user=user, kind="registration", enabled=False)
    bans.ban_user(user, by=admin_user)
    row = EmailLog.objects.get(kind="account_notice")
    assert row.status == "sent" and len(mail.outbox) == 1


def test_a_failing_email_does_not_undo_the_ban(admin_user, settings, monkeypatch):
    from resources import emailing

    def boom(*args, **kwargs):
        raise RuntimeError("mail server down")

    monkeypatch.setitem(emailing._SENDERS, "console", boom)
    user = student()
    ban = bans.ban_user(user, by=admin_user)
    assert bans.active_ban(user) == ban
    assert EmailLog.objects.get(kind="account_notice").status == "failed"


def test_the_ban_records_who_and_when(admin_user):
    before = timezone.now()
    ban = bans.ban_user(student(), by=admin_user, reason="  Spam  ")
    assert ban.banned_by == admin_user and before <= ban.banned_at <= timezone.now()
    assert ban.reason == "Spam" and ban.is_active and ban.lifted_at is None


def test_only_one_ban_can_be_active_at_a_time(admin_user):
    user = student()
    bans.ban_user(user, by=admin_user)
    with pytest.raises(IntegrityError), transaction.atomic():
        AccountBan.objects.create(user=user, banned_by=admin_user)


# --- lifting a ban -----------------------------------------------------------------------------------


def test_lifting_a_ban_restores_sign_in_at_once_and_keeps_the_history(client, admin_user):
    user = student()
    ban = bans.ban_user(user, by=admin_user, reason="Spam")
    assert sign_in(client).status_code == 403
    bans.lift_ban(ban, by=admin_user)
    ban.refresh_from_db()
    assert not ban.is_active and ban.lifted_by == admin_user and ban.lifted_at is not None
    assert bans.active_ban(user) is None
    assert sign_in(client).status_code == 302 and signed_in(client)
    assert AccountBan.objects.filter(user=user).count() == 1


def test_lifting_twice_changes_nothing(admin_user):
    ban = bans.ban_user(student(), by=admin_user)
    bans.lift_ban(ban, by=admin_user)
    first = AccountBan.objects.get(pk=ban.pk).lifted_at
    bans.lift_ban(ban, by=User.objects.create_superuser("other", "o@x.edu", PASSWORD))
    assert AccountBan.objects.get(pk=ban.pk).lifted_at == first
    assert AccountBan.objects.get(pk=ban.pk).lifted_by == admin_user


def test_a_student_can_be_suspended_again_after_a_ban_is_lifted(admin_user):
    user = student()
    bans.lift_ban(bans.ban_user(user, by=admin_user), by=admin_user)
    second = bans.ban_user(user, by=admin_user, reason="Again")
    assert bans.active_ban(user) == second and AccountBan.objects.filter(user=user).count() == 2


# --- the admin ---------------------------------------------------------------------------------------


@pytest.fixture
def admin_client(client, admin_user):
    client.force_login(admin_user)
    return client


def test_the_admin_form_suspends_with_the_signed_in_admin_and_the_time(admin_client, admin_user):
    user = student()
    victim = Client()
    sign_in(victim)
    response = admin_client.post(
        reverse("admin:resources_accountban_add"), {"user": user.pk, "reason": "Spam in tips"}
    )
    assert response.status_code == 302
    ban = AccountBan.objects.get(user=user)
    assert ban.banned_by == admin_user and ban.reason == "Spam in tips" and ban.is_active
    assert session_count(user) == 0 and victim.get(reverse("my_events")).status_code == 302
    assert mail.outbox[-1].subject == "Your Campus Compass account was suspended"


def test_the_admin_will_not_suspend_staff_or_an_account_already_suspended(admin_client, admin_user):
    staff = User.objects.create_user("staffer", "s@charlotte.edu", PASSWORD, is_staff=True)
    url = reverse("admin:resources_accountban_add")
    for target in (admin_user, staff):
        page = admin_client.post(url, {"user": target.pk}).content.decode()
        assert "Staff accounts can" in page
    user = student()
    bans.ban_user(user, by=admin_user)
    page = admin_client.post(url, {"user": user.pk}).content.decode()
    assert "already suspended" in page
    assert AccountBan.objects.filter(user=admin_user).count() == 0
    assert AccountBan.objects.filter(user=user).count() == 1


def test_the_admin_action_lifts_a_ban(admin_client, admin_user, client):
    user = student()
    ban = bans.ban_user(user, by=admin_user)
    response = admin_client.post(
        reverse("admin:resources_accountban_changelist"),
        {"action": "lift_selected", "_selected_action": [ban.pk]},
        follow=True,
    )
    assert "Lifted 1 suspension." in response.content.decode()
    ban.refresh_from_db()
    assert not ban.is_active and ban.lifted_by == admin_user
    assert sign_in(Client()).status_code == 302


def test_an_existing_ban_cannot_be_edited_in_the_admin(admin_client, admin_user):
    ban = bans.ban_user(student(), by=admin_user, reason="Spam")
    page = admin_client.get(
        reverse("admin:resources_accountban_change", args=[ban.pk])
    ).content.decode()
    assert "Spam" in page and 'name="_save"' not in page
    admin_client.post(
        reverse("admin:resources_accountban_change", args=[ban.pk]),
        {"reason": "Changed", "_save": ""},
    )
    ban.refresh_from_db()
    assert ban.reason == "Spam"


def test_the_list_shows_status_and_is_searchable(admin_client, admin_user):
    bans.ban_user(student("findme"), by=admin_user, reason="Spam")
    lifted = bans.ban_user(student("other"), by=admin_user)
    bans.lift_ban(lifted, by=admin_user)
    url = reverse("admin:resources_accountban_changelist")
    html = admin_client.get(url, {"q": "findme"}).content.decode()
    assert "findme" in html and "Suspended" in html and "other" not in html.replace("other_", "")
    assert "Lifted" in admin_client.get(url).content.decode()


def test_only_staff_can_open_the_suspensions(client):
    client.force_login(student())
    assert client.get(reverse("admin:resources_accountban_add")).status_code == 302
    assert Client().get(reverse("admin:resources_accountban_changelist")).status_code == 302


def test_a_suspended_account_stays_suspended_across_a_password_reset(client, admin_user):
    user = student()
    bans.ban_user(user, by=admin_user)
    from django.contrib.auth.tokens import default_token_generator
    from django.utils.encoding import force_bytes
    from django.utils.http import urlsafe_base64_encode

    path = reverse(
        "password_reset_confirm",
        args=[
            urlsafe_base64_encode(force_bytes(user.pk)),
            default_token_generator.make_token(user),
        ],
    )
    client.post(
        path, {"new_password1": "copper-river-window-77", "new_password2": "copper-river-window-77"}
    )
    assert sign_in(Client(), password="copper-river-window-77").status_code == 403


def test_a_ban_older_than_today_still_counts():
    user = student()
    AccountBan.objects.create(user=user, banned_at=timezone.now() - timedelta(days=400))
    assert bans.active_ban(user) is not None

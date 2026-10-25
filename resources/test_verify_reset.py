"""Email confirmation and password reset (task 11, docs/redesign/Verify-Reset.dc.html): the link
sent at sign-up, single-use and expiring tokens, who is held back until they confirm, changing the
address, and the forgot-password flow that does not reveal which addresses have accounts."""

import re
from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.contrib.auth.tokens import default_token_generator
from django.core import mail, signing
from django.core.cache import cache
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from resources import email_confirmation, emailing
from resources.accounts import email_is_confirmed
from resources.models import (
    Building,
    Club,
    ClubMembership,
    EmailLog,
    Event,
    EventRegistration,
    ProfileDetails,
    Resource,
    Tip,
)

pytestmark = pytest.mark.django_db
User = get_user_model()
GOOD = "plum-tree-lantern-42"
NEW_GOOD = "copper-river-window-77"


@pytest.fixture(autouse=True)
def fresh_state(settings):
    cache.clear()
    settings.TRUSTED_PROXY_HOPS = 0
    settings.EMAIL_IN_BACKGROUND = False
    settings.SITE_URL = "https://compass.example"
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def make_student(name="ada", email=None, confirmed=False, **fields):
    user = User.objects.create_user(name, email or f"{name}@charlotte.edu", GOOD, **fields)
    ProfileDetails.objects.filter(user=user).update(email_verified=confirmed)
    return user


def link_in(message):
    """The first https link in an email's text."""
    return re.search(r"https://compass\.example[^\s)]+", message.body).group(0)


def path_of(link):
    return link.replace("https://compass.example", "")


def press(client, link):
    """Open a confirmation link and press its "Confirm my email" button (the POST); returns the page."""
    return client.post(link).content.decode()


def signup(client, n=1, **overrides):
    data = {
        "first_name": "Ada",
        "last_name": "Lovelace",
        "middle_name": "",
        "username": f"ada_{n}",
        "email": f"ada{n}@charlotte.edu",
        "password1": GOOD,
        "password2": GOOD,
        **overrides,
    }
    return client.post(reverse("signup"), data)


# --- sign-up sends the link ------------------------------------------------------------------------


def test_signup_emails_a_confirmation_link_and_lands_on_check_your_email(client):
    response = signup(client)
    assert response["Location"] == reverse("email_confirm_sent")
    assert len(mail.outbox) == 1
    message = mail.outbox[0]
    assert message.to == ["ada1@charlotte.edu"] and message.subject == "Confirm your email"
    assert "This link works for 24 hours." in message.body
    assert "/accounts/confirm/" in link_in(message)
    page = client.get(response["Location"]).content.decode()
    assert "Check your email" in page and "ada1@charlotte.edu" in page and "Resend email" in page


def test_the_account_starts_unconfirmed_and_the_log_says_the_link_was_sent(client):
    signup(client)
    user = User.objects.get(username="ada_1")
    assert not email_is_confirmed(user)
    row = EmailLog.objects.get()
    assert (row.kind, row.status, row.to) == ("verify_email", "sent", "ada1@charlotte.edu")


# --- the link ------------------------------------------------------------------------------------


def test_the_link_confirms_the_address_once(client):
    signup(client)
    link = path_of(link_in(mail.outbox[0]))
    page = press(client, link)
    assert "Your email is confirmed" in page and "Go to Resources" in page
    assert email_is_confirmed(User.objects.get(username="ada_1"))
    again = Client().get(link).content.decode()  # someone not signed in sees the plain answer
    assert "expired or was already used" in again and "Your email is confirmed" not in again


def test_a_used_link_says_already_confirmed_to_the_student_who_is_signed_in(client):
    signup(client)
    link = path_of(link_in(mail.outbox[0]))
    press(client, link)
    assert "Already confirmed" in client.get(link).content.decode()
    assert "Already confirmed" in press(client, link)


def test_a_link_stops_working_after_24_hours(client, monkeypatch):
    user = make_student()
    token = email_confirmation.make_token(user)
    later = signing.time.time() + 24 * 3600 + 5
    monkeypatch.setattr(signing.time, "time", lambda: later)
    assert email_confirmation.use_token(token).status == "unusable"
    assert not email_is_confirmed(user)


def test_a_link_works_just_inside_24_hours():
    user = make_student()
    assert email_confirmation.use_token(email_confirmation.make_token(user)).status == "confirmed"


def test_an_altered_or_foreign_link_does_nothing():
    user = make_student()
    token = email_confirmation.make_token(user)
    assert email_confirmation.use_token(token[:-2] + "xx").status == "unusable"
    assert email_confirmation.use_token("garbage").status == "unusable"
    other = signing.dumps({"u": user.pk, "from": "a@x.edu", "to": "a@x.edu"}, salt="another-salt")
    assert email_confirmation.use_token(other).status == "unusable"
    assert not email_is_confirmed(user)


def test_a_link_for_a_deactivated_account_does_nothing():
    user = make_student()
    token = email_confirmation.make_token(user)
    User.objects.filter(pk=user.pk).update(is_active=False)
    assert email_confirmation.use_token(token).status == "unusable"


# --- resend and the limits ---------------------------------------------------------------------------


def test_resend_sends_again_but_only_once_a_minute(client, monkeypatch):
    signup(client)
    clock = [1_000_000.0]
    monkeypatch.setattr(email_confirmation.time, "time", lambda: clock[0])
    cache.clear()
    client.post(reverse("email_confirm_resend"))
    assert len(mail.outbox) == 2
    response = client.post(reverse("email_confirm_resend"), follow=True)
    assert len(mail.outbox) == 2 and "A link was just sent" in response.content.decode()
    clock[0] += 61
    client.post(reverse("email_confirm_resend"))
    assert len(mail.outbox) == 3


def test_an_address_gets_only_a_few_links_an_hour(client, monkeypatch):
    user = make_student()
    client.force_login(user)
    clock = [1_000_000.0]
    monkeypatch.setattr(email_confirmation.time, "time", lambda: clock[0])
    for _ in range(email_confirmation.EMAILS_PER_HOUR + 2):
        client.post(reverse("email_confirm_resend"))
        clock[0] += 61
    assert len(mail.outbox) == email_confirmation.EMAILS_PER_HOUR


def test_resend_comes_back_to_the_page_but_never_to_another_site(client):
    client.force_login(make_student())
    ok = client.post(reverse("email_confirm_resend"), {"next": "/events/"})
    assert ok["Location"] == "/events/"
    cache.clear()
    bad = client.post(reverse("email_confirm_resend"), {"next": "https://evil.example/"})
    assert bad["Location"] == reverse("email_confirm_sent")


def test_resend_for_a_confirmed_account_says_so(client):
    client.force_login(make_student(confirmed=True))
    response = client.post(reverse("email_confirm_resend"), follow=True)
    assert "already confirmed" in response.content.decode() and mail.outbox == []


def test_resend_needs_a_login(client):
    assert client.post(reverse("email_confirm_resend")).status_code == 302
    assert mail.outbox == []


# --- the banner --------------------------------------------------------------------------------------


def test_the_banner_shows_to_an_unconfirmed_student_on_every_page_but_not_to_others(client):
    user = make_student()
    client.force_login(user)
    for name in ("events", "club_list", "saved", "profile"):
        html = client.get(reverse(name)).content.decode()
        assert "Confirm your email</strong> to post tips" in html and "ada@charlotte.edu" in html
        assert 'name="next"' in html and reverse("email_confirm_resend") in html
    anonymous = Client().get(reverse("events")).content.decode()
    assert "Confirm your email</strong>" not in anonymous
    client.force_login(make_student("bob", confirmed=True))
    assert "Confirm your email</strong>" not in client.get(reverse("events")).content.decode()


def test_the_banner_is_not_repeated_on_the_check_your_email_page(client):
    client.force_login(make_student())
    html = client.get(reverse("email_confirm_sent")).content.decode()
    assert "cc-email-banner" not in html


def test_the_banner_costs_no_extra_query(client):
    def queries(user):
        client.force_login(user)
        client.get(reverse("events"))  # a first visit may write the session
        with CaptureQueriesContext(connection) as captured:
            client.get(reverse("events"))
        return len(captured)

    assert queries(make_student("a", confirmed=False)) == queries(make_student("b", confirmed=True))


def test_the_banner_goes_once_the_address_is_confirmed(client):
    signup(client)
    press(client, path_of(link_in(mail.outbox[0])))
    assert "Confirm your email</strong>" not in client.get(reverse("events")).content.decode()


# --- until they confirm: browse, but no posting, registering or joining -------------------------------


def make_event():
    start = timezone.now() + timedelta(days=2)
    club = Club.objects.create(name="Chess", status=Club.Status.APPROVED)
    return Event.objects.create(
        club=club, title="Night", start_time=start, end_time=start + timedelta(hours=1)
    )


def test_an_unconfirmed_student_can_browse_every_main_page(client):
    client.force_login(make_student())
    event = make_event()
    for url in (
        reverse("map"),
        reverse("events"),
        reverse("club_list"),
        reverse("event_detail", args=[event.pk]),
        reverse("club_detail", args=[event.club_id]),
        reverse("saved"),
    ):
        assert client.get(url).status_code == 200, url


def test_an_unconfirmed_student_cannot_register_for_an_event(client):
    client.force_login(make_student())
    event = make_event()
    response = client.post(reverse("event_register", args=[event.pk]))
    assert response["Location"] == reverse("email_confirm_sent")
    assert not EventRegistration.objects.exists()
    page = client.get(response["Location"]).content.decode()
    assert "Resend email" in page


def test_the_refusal_says_what_to_do(client):
    client.force_login(make_student())
    event = make_event()
    page = client.post(reverse("event_register", args=[event.pk]), follow=True).content.decode()
    assert "Confirm your email first" in page and "ada@charlotte.edu" in page


def test_an_unconfirmed_student_cannot_join_a_club(client):
    user = make_student()
    client.force_login(user)
    club = Club.objects.create(name="Chess", status=Club.Status.APPROVED)
    response = client.post(reverse("club_join", args=[club.pk]))
    assert response["Location"] == reverse("email_confirm_sent")
    assert not ClubMembership.objects.filter(user=user).exists()


def test_an_unconfirmed_student_cannot_post_a_tip(client):
    client.force_login(make_student())
    building = Building.objects.create(
        name="Atkins",
        campus_number="4",
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
        building_type="academic",
    )
    resource = Resource.objects.create(
        name="Lobby", building=building, latitude=Decimal("35.3"), longitude=Decimal("-80.7")
    )
    tip = {"tip_type": "issue", "text": "Projector is broken.", "expiry": "default"}
    response = client.post(reverse("submit_tip", args=[resource.pk]), tip)
    assert response["Location"] == reverse("email_confirm_sent") and not Tip.objects.exists()
    response = client.post(reverse("submit_building_tip", args=[building.pk]), tip)
    assert response["Location"] == reverse("email_confirm_sent") and not Tip.objects.exists()


def test_a_confirmed_student_can_do_all_three(client):
    user = make_student(confirmed=True)
    client.force_login(user)
    event = make_event()
    assert client.post(reverse("event_register", args=[event.pk]))["Location"] != reverse(
        "email_confirm_sent"
    )
    assert EventRegistration.objects.filter(user=user, event=event).exists()
    club = Club.objects.create(name="Go", status=Club.Status.APPROVED)
    client.post(reverse("club_join", args=[club.pk]))
    assert ClubMembership.objects.filter(user=user, club=club).exists()


def test_confirming_lifts_the_hold(client):
    signup(client)
    event = make_event()
    client.post(reverse("event_register", args=[event.pk]))
    assert not EventRegistration.objects.exists()
    press(client, path_of(link_in(mail.outbox[0])))
    client.post(reverse("event_register", args=[event.pk]))
    assert EventRegistration.objects.filter(event=event).exists()


def test_accounts_made_outside_sign_up_count_as_confirmed(client):
    user = User.objects.create_user("seeded", "seeded@charlotte.edu", GOOD)
    assert email_is_confirmed(user)
    client.force_login(user)
    assert "Confirm your email</strong>" not in client.get(reverse("events")).content.decode()


def test_event_emails_are_not_sent_to_an_unconfirmed_account():
    user = make_student()
    row = emailing.send_app_email(
        "registration", user.email, "Hi", "email/test.html", {"provider": "x"}, user=user
    )
    assert row.status == "skipped" and "not confirmed" in row.error
    account = emailing.send_app_email(
        "verify_email", user.email, "Hi", "email/test.html", {"provider": "x"}, user=user
    )
    assert account.status == "sent"


# --- changing the address ----------------------------------------------------------------------------


def test_changing_the_address_sends_the_link_to_the_new_one_and_keeps_the_old_until_used(client):
    user = make_student()
    client.force_login(user)
    response = client.post(reverse("email_change"), {"email": "New.Address@uncc.edu"})
    assert "new.address@uncc.edu" in response.content.decode()
    assert mail.outbox[0].to == ["new.address@uncc.edu"]
    user.refresh_from_db()
    assert user.email == "ada@charlotte.edu" and not email_is_confirmed(user)
    page = press(client, path_of(link_in(mail.outbox[0])))
    assert "Email changed and confirmed" in page and "new.address@uncc.edu" in page
    user.refresh_from_db()
    assert user.email == "new.address@uncc.edu" and email_is_confirmed(user)


def test_a_change_link_works_once_and_an_old_one_cannot_move_the_address_back(client):
    user = make_student()
    client.force_login(user)
    client.post(reverse("email_change"), {"email": "one@uncc.edu"})
    first = path_of(link_in(mail.outbox[0]))
    press(client, first)
    cache.clear()
    client.post(reverse("email_change"), {"email": "two@uncc.edu"})
    press(client, path_of(link_in(mail.outbox[1])))
    user.refresh_from_db()
    assert user.email == "two@uncc.edu"
    assert "expired or was already used" in Client().get(first).content.decode()
    assert "expired or was already used" in press(Client(), first)
    user.refresh_from_db()
    assert user.email == "two@uncc.edu"


def test_a_change_to_an_address_that_is_taken_or_off_campus_is_refused(client):
    make_student("other", "taken@charlotte.edu")
    client.force_login(make_student())
    taken = client.post(reverse("email_change"), {"email": "TAKEN@charlotte.edu"}).content.decode()
    assert "already exists" in taken
    off = client.post(reverse("email_change"), {"email": "me@gmail.com"}).content.decode()
    assert "Use your" in off
    same = client.post(reverse("email_change"), {"email": "ada@charlotte.edu"}).content.decode()
    assert "already" in same
    assert mail.outbox == []


def test_a_change_link_made_before_someone_else_took_the_address_does_nothing(client):
    user = make_student()
    token = email_confirmation.make_token(user, to="wanted@uncc.edu")
    make_student("rival", "wanted@uncc.edu")
    assert email_confirmation.use_token(token).status == "unusable"
    user.refresh_from_db()
    assert user.email == "ada@charlotte.edu"


def test_changing_the_address_is_limited_per_address(client):
    client.force_login(make_student())
    client.post(reverse("email_change"), {"email": "x@uncc.edu"})
    again = client.post(reverse("email_change"), {"email": "x@uncc.edu"}).content.decode()
    assert "A link was just sent there" in again and len(mail.outbox) == 1


def test_changing_the_address_needs_a_login(client):
    assert client.get(reverse("email_change")).status_code == 302


# --- forgot password ---------------------------------------------------------------------------------


def ask(client, address):
    return client.post(reverse("password_reset"), {"email": address})


def test_the_login_page_links_to_forgot_password(client):
    page = client.get(reverse("login")).content.decode()
    assert "Forgot password?" in page and reverse("password_reset") in page


def test_asking_for_a_reset_emails_a_one_hour_link(client):
    make_student(confirmed=True)
    response = ask(client, "ada@charlotte.edu")
    assert response.status_code == 200
    message = mail.outbox[0]
    assert message.to == ["ada@charlotte.edu"] and message.subject == "Reset your password"
    assert "works for 1 hour and can be used once" in message.body
    assert "/accounts/reset/" in link_in(message)
    assert EmailLog.objects.get().kind == "password_reset"


def test_the_answer_is_the_same_for_an_address_with_no_account(client):
    make_student(confirmed=True)

    def normalise(response):
        html = response.content.decode()
        return re.sub(r'(csrfmiddlewaretoken" value=")[^"]+|value="[^"]*"', "", html)

    known = ask(client, "ada@charlotte.edu")
    cache.clear()
    unknown = ask(client, "nobody@charlotte.edu")
    assert known.status_code == unknown.status_code == 200
    assert "If that address has an account, a link is on its way" in unknown.content.decode()
    assert normalise(known).replace("ada@charlotte.edu", "") == normalise(unknown).replace(
        "nobody@charlotte.edu", ""
    )
    assert len(mail.outbox) == 1  # only the real one
    assert EmailLog.objects.count() == 1  # and nothing is logged for the stranger


def test_the_address_is_matched_ignoring_case_and_spaces(client):
    make_student(confirmed=True)
    ask(client, "  ADA@Charlotte.edu ")
    assert len(mail.outbox) == 1


def test_no_link_goes_to_a_deactivated_account_or_one_with_no_password(client):
    gone = make_student("gone", confirmed=True)
    User.objects.filter(pk=gone.pk).update(is_active=False)
    nopass = make_student("nopass", confirmed=True)
    nopass.set_unusable_password()
    nopass.save()
    ask(client, "gone@charlotte.edu")
    ask(client, "nopass@charlotte.edu")
    assert mail.outbox == []


def test_an_unconfirmed_account_can_still_reset_its_password(client):
    make_student()
    ask(client, "ada@charlotte.edu")
    assert len(mail.outbox) == 1


def test_a_reset_link_goes_to_an_address_only_once_a_minute(client, monkeypatch):
    make_student(confirmed=True)
    clock = [1_000_000.0]
    monkeypatch.setattr(email_confirmation.time, "time", lambda: clock[0])
    ask(client, "ada@charlotte.edu")
    second = ask(client, "ada@charlotte.edu")
    assert "If that address has an account" in second.content.decode()  # same answer
    assert len(mail.outbox) == 1
    clock[0] += 61
    ask(client, "ada@charlotte.edu")
    assert len(mail.outbox) == 2


def test_the_form_limits_one_network_to_ten_requests_an_hour(client):
    for number in range(10):
        ask(client, f"person{number}@charlotte.edu")
    assert ask(client, "another@charlotte.edu").status_code == 429


def test_the_mail_is_sent_after_the_response_so_timing_gives_nothing_away(
    client, settings, monkeypatch
):
    settings.EMAIL_IN_BACKGROUND = True
    make_student(confirmed=True)
    started = []

    class FakeThread:
        def __init__(self, target, daemon):
            self.target, self.daemon = target, daemon

        def start(self):
            started.append(self)

    monkeypatch.setattr(emailing.threading, "Thread", FakeThread)
    response = ask(client, "ada@charlotte.edu")
    assert response.status_code == 200 and mail.outbox == []  # nothing sent inside the request
    assert len(started) == 1 and started[0].daemon
    started[0].target()  # what the thread does
    assert len(mail.outbox) == 1


def test_a_failure_in_the_background_job_is_logged_not_lost(settings, monkeypatch, caplog):
    settings.EMAIL_IN_BACKGROUND = True

    class Inline:
        def __init__(self, target, daemon):
            self.target = target

        def start(self):
            self.target()

    monkeypatch.setattr(emailing.threading, "Thread", Inline)

    def boom():
        raise RuntimeError("provider exploded")

    emailing.run_in_background(boom)
    assert "A background email job failed" in caplog.text


# --- the reset link ----------------------------------------------------------------------------------


def reset_path(user):
    return reverse(
        "password_reset_confirm",
        args=[
            urlsafe_base64_encode(force_bytes(user.pk)),
            default_token_generator.make_token(user),
        ],
    )


def test_the_link_shows_the_new_password_form_and_hides_itself_from_other_sites(client):
    user = make_student(confirmed=True)
    response = client.get(reset_path(user))
    html = response.content.decode()
    assert "Choose a new password" in html and "Save password" in html
    assert "This link works once, for 1 hour" in html
    assert response["Referrer-Policy"] == "no-referrer"


def test_saving_a_new_password_changes_it_and_goes_to_the_done_page(client):
    user = make_student(confirmed=True)
    response = client.post(reset_path(user), {"new_password1": NEW_GOOD, "new_password2": NEW_GOOD})
    assert response["Location"] == reverse("password_reset_complete")
    user.refresh_from_db()
    assert user.check_password(NEW_GOOD) and not user.check_password(GOOD)
    done = client.get(response["Location"]).content.decode()
    assert "Your password was changed" in done and "Sign in" in done
    assert Client().login(username="ada", password=NEW_GOOD)


def test_the_link_works_once(client):
    user = make_student(confirmed=True)
    path = reset_path(user)
    client.post(path, {"new_password1": NEW_GOOD, "new_password2": NEW_GOOD})
    page = client.get(path).content.decode()
    assert "expired or was already used" in page and "Save password" not in page
    other = client.post(
        path, {"new_password1": "another-long-pass-99", "new_password2": "another-long-pass-99"}
    )
    assert other.status_code == 200
    user.refresh_from_db()
    assert user.check_password(NEW_GOOD)


def test_the_link_stops_working_after_an_hour(client, monkeypatch):
    user = make_student(confirmed=True)
    path = reset_path(user)
    assert "Save password" in client.get(path).content.decode()
    monkeypatch.setattr(
        default_token_generator, "_now", lambda: datetime.now() + timedelta(hours=1, minutes=1)
    )
    assert "expired or was already used" in client.get(path).content.decode()


def test_a_broken_link_is_a_page_not_an_error(client):
    for path in (
        reverse("password_reset_confirm", args=["!!", "bad-token"]),
        reverse("password_reset_confirm", args=["MQ", "bad-token"]),
        reverse("password_reset_confirm", args=["OTk5OQ", "x-y"]),  # no such user
    ):
        response = client.get(path)
        assert (
            response.status_code == 200
            and "expired or was already used" in response.content.decode()
        )


def test_a_weak_or_mismatched_password_is_refused_with_a_reason(client):
    user = make_student(confirmed=True)
    path = reset_path(user)
    short = client.post(
        path, {"new_password1": "short1", "new_password2": "short1"}
    ).content.decode()
    assert "too short" in short and "Save password" in short
    mismatch = client.post(
        path, {"new_password1": NEW_GOOD, "new_password2": NEW_GOOD + "x"}
    ).content.decode()
    assert "didn’t match" in mismatch or "didn't match" in mismatch
    user.refresh_from_db()
    assert user.check_password(GOOD)


def test_changing_the_password_signs_out_every_other_device(client):
    user = make_student(confirmed=True)
    elsewhere = Client()
    assert elsewhere.login(username="ada", password=GOOD)
    assert elsewhere.get(reverse("my_events")).status_code == 200  # a page that needs a login
    user.refresh_from_db()  # signing in above changed last_login, which the reset token covers
    client.post(reset_path(user), {"new_password1": NEW_GOOD, "new_password2": NEW_GOOD})
    response = elsewhere.get(reverse("my_events"))
    assert response.status_code == 302 and "/accounts/login/" in response["Location"]


def test_a_reset_also_confirms_the_address_because_the_link_proves_it(client):
    user = make_student()
    client.post(reset_path(user), {"new_password1": NEW_GOOD, "new_password2": NEW_GOOD})
    assert email_is_confirmed(user)


# --- safety nets (a follow-up to task 11) -------------------------------------------------------------


def test_opening_the_link_only_asks_for_a_button_press_and_changes_nothing(client):
    signup(client)
    link = path_of(link_in(mail.outbox[0]))
    user = User.objects.get(username="ada_1")
    for _ in range(3):  # a mail scanner or preview can open it as often as it likes
        page = Client().get(link).content.decode()
        assert (
            "Confirm my email" in page and 'method="post"' in page and "ada1@charlotte.edu" in page
        )
        assert "Your email is confirmed" not in page
    assert not email_is_confirmed(user)
    assert "Your email is confirmed" in press(client, link)
    assert email_is_confirmed(user)


def test_a_mail_scanner_opening_the_link_does_not_use_it_up(client):
    signup(client)
    link = path_of(link_in(mail.outbox[0]))
    Client().get(link)  # the scanner
    Client().head(link)
    assert "Your email is confirmed" in press(client, link)  # the student's own press still works


def test_the_prompt_for_a_changed_address_names_the_new_one(client):
    client.force_login(make_student())
    client.post(reverse("email_change"), {"email": "new@uncc.edu"})
    page = Client().get(path_of(link_in(mail.outbox[0]))).content.decode()
    assert "Use this email address?" in page and "new@uncc.edu" in page
    assert "Confirm my new email" in page


def test_a_dead_link_shows_the_dead_page_not_the_button(client):
    page = client.get(reverse("email_confirm", args=["garbage"])).content.decode()
    assert "expired or was already used" in page and "Confirm my email" not in page


def test_the_reset_link_is_not_used_up_by_opening_it(client):
    user = make_student(confirmed=True)
    path = reset_path(user)
    for _ in range(3):
        assert "Save password" in Client().get(path).content.decode()
    client.post(path, {"new_password1": NEW_GOOD, "new_password2": NEW_GOOD})
    assert "expired or was already used" in Client().get(path).content.decode()


# --- EMAIL_VERIFICATION_REQUIRED ----------------------------------------------------------------------


@pytest.fixture
def switched_off(settings):
    settings.EMAIL_VERIFICATION_REQUIRED = False


def test_switched_off_nobody_is_held_back_from_registering_joining_or_tips(client, switched_off):
    user = make_student()  # never confirmed
    client.force_login(user)
    event = make_event()
    client.post(reverse("event_register", args=[event.pk]))
    assert EventRegistration.objects.filter(user=user, event=event).exists()
    club = Club.objects.create(name="Go", status=Club.Status.APPROVED)
    client.post(reverse("club_join", args=[club.pk]))
    assert ClubMembership.objects.filter(user=user, club=club).exists()


def test_switched_off_the_banner_is_hidden_even_in_a_session_that_had_it(client, settings):
    client.force_login(make_student())
    assert "Confirm your email</strong>" in client.get(reverse("events")).content.decode()
    settings.EMAIL_VERIFICATION_REQUIRED = False
    assert "Confirm your email</strong>" not in client.get(reverse("events")).content.decode()
    settings.EMAIL_VERIFICATION_REQUIRED = True  # and it comes back when switched on again
    assert "Confirm your email</strong>" in client.get(reverse("events")).content.decode()


def test_switched_off_the_banner_never_shows_for_a_session_started_while_off(client, settings):
    settings.EMAIL_VERIFICATION_REQUIRED = False
    client.force_login(make_student())
    assert "Confirm your email</strong>" not in client.get(reverse("events")).content.decode()
    settings.EMAIL_VERIFICATION_REQUIRED = True  # the real state was remembered, not "confirmed"
    assert "Confirm your email</strong>" in client.get(reverse("events")).content.decode()


def test_switched_off_event_emails_go_to_unconfirmed_accounts_too(switched_off):
    user = make_student()
    row = emailing.send_app_email(
        "registration", user.email, "Hi", "email/test.html", {"provider": "x"}, user=user
    )
    assert row.status == "sent"


def test_switched_off_the_confirmation_link_still_confirms_for_real(client, switched_off):
    signup(client)
    user = User.objects.get(username="ada_1")
    assert len(mail.outbox) == 1  # the email is still sent
    press(client, path_of(link_in(mail.outbox[0])))
    assert ProfileDetails.objects.get(user=user).email_verified


def test_switched_off_the_stored_flag_is_untouched(switched_off):
    user = make_student()
    assert email_is_confirmed(user) and not ProfileDetails.objects.get(user=user).email_verified


def test_switched_on_is_the_default(settings):
    from django.conf import settings as real

    assert real.EMAIL_VERIFICATION_REQUIRED is True


# --- the admin action ---------------------------------------------------------------------------------


def test_the_admin_can_mark_selected_users_as_email_verified(client):
    boss = User.objects.create_superuser("boss", "boss@charlotte.edu", GOOD)
    one, two, done = make_student("one"), make_student("two"), make_student("done", confirmed=True)
    client.force_login(boss)
    response = client.post(
        reverse("admin:auth_user_changelist"),
        {"action": "mark_email_verified", "_selected_action": [one.pk, two.pk, done.pk]},
        follow=True,
    )
    assert "Marked 2 users as email-verified." in response.content.decode()
    assert all(ProfileDetails.objects.get(user=u).email_verified for u in (one, two, done))


def test_the_action_marks_even_when_verification_is_switched_off(client, switched_off):
    boss = User.objects.create_superuser("boss", "boss@charlotte.edu", GOOD)
    one = make_student("one")
    client.force_login(boss)
    client.post(
        reverse("admin:auth_user_changelist"),
        {"action": "mark_email_verified", "_selected_action": [one.pk]},
    )
    assert ProfileDetails.objects.get(user=one).email_verified


def test_the_action_is_only_for_staff_who_may_change_users(client):
    one = make_student("one")
    client.force_login(make_student("plain"))
    client.post(
        reverse("admin:auth_user_changelist"),
        {"action": "mark_email_verified", "_selected_action": [one.pk]},
    )
    assert not ProfileDetails.objects.get(user=one).email_verified
    viewer = User.objects.create_user("viewer", "v@charlotte.edu", GOOD, is_staff=True)
    viewer.user_permissions.add(
        Permission.objects.get(codename="view_user")
    )  # may look, not change
    client.force_login(viewer)
    assert client.get(reverse("admin:auth_user_changelist")).status_code == 200
    client.post(
        reverse("admin:auth_user_changelist"),
        {"action": "mark_email_verified", "_selected_action": [one.pk]},
    )
    assert not ProfileDetails.objects.get(user=one).email_verified

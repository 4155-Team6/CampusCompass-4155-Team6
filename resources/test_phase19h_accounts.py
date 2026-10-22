"""Phase 19h-1 (Group B): sign-up, the Campus Compass ID, log in and per-IP limits.

docs/pipeline/group-b/17-phase19-remaining-plan.md Phase 6. No email is
sent anywhere (19h-2 is not built: email of any kind is out of scope, master
plan section 7). Passwords below are made up for these tests only; the seed
password is never written here (the demo-login test reads it from the seed
module). Every test starts and ends with an empty cache so the rate-limit
counters never leak into other tests.
"""

import datetime
import threading
from unittest import mock

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, connection
from django.db.migrations.executor import MigrationExecutor
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from resources import accounts
from resources.accounts import CAMPUS_ID_START, account_for, create_student
from resources.auth_rate_limit import client_ip
from resources.models import UserAccount

User = get_user_model()
GOOD_PASSWORD = "lantern-rivet-42"  # 16 characters, invented for these tests


@pytest.fixture(autouse=True)
def _clean_cache():
    cache.clear()
    yield
    cache.clear()


def _signup_data(**overrides):
    data = {
        "first_name": "Jeremy",
        "last_name": "Karr",
        "middle_name": "",
        "username": "jkarr_1",
        "email": "JKarr@Charlotte.edu",
        "password1": GOOD_PASSWORD,
        "password2": GOOD_PASSWORD,
    }
    data.update(overrides)
    return data


def _errors(response, field):
    return response.context["form"].errors.get(field, [])


# --- sign-up -------------------------------------------------------------------


@pytest.mark.django_db
def test_signup_creates_the_user_and_account_logs_in_and_lands_on_profile(client):
    UserAccount.objects.create(user=User.objects.create_user("earlier"), campus_id=100007)

    response = client.post(reverse("signup"), _signup_data())

    assert response.status_code == 302
    assert response.url == "/profile/"
    user = User.objects.get(username="jkarr_1")
    assert user.email == "jkarr@charlotte.edu"
    assert user.check_password(GOOD_PASSWORD)
    account = user.account
    assert account.campus_id == 100008
    assert account.email_verified is False
    assert account.middle_name == ""
    assert client.session["_auth_user_id"] == str(user.pk)
    profile = client.get(response.url).content.decode()
    assert "Campus Compass ID 100008" in profile
    assert 'title="Not your UNCC 49er ID"' in profile
    assert "Welcome to Campus Compass." in profile
    assert "Test account" not in profile
    assert len(mail.outbox) == 0


@pytest.mark.django_db
def test_first_ever_signup_gets_the_starting_id(client):
    client.post(reverse("signup"), _signup_data())
    assert UserAccount.objects.get().campus_id == CAMPUS_ID_START == 100001


@pytest.mark.django_db
def test_duplicate_username_or_email_in_any_case_is_refused(client):
    client.post(reverse("signup"), _signup_data())
    client.logout()

    by_username = client.post(
        reverse("signup"), _signup_data(username="JKARR_1", email="other@charlotte.edu")
    )
    assert "That username is taken." in _errors(by_username, "username")

    by_email = client.post(
        reverse("signup"), _signup_data(username="someone_else", email="jkarr@CHARLOTTE.EDU")
    )
    assert "An account already uses that email." in _errors(by_email, "email")
    assert User.objects.count() == 1


@pytest.mark.django_db
@pytest.mark.parametrize(
    "email", ["x@gmail.com", "x@evilcharlotte.edu", "x@charlotte.edu.evil.com"]
)
def test_only_the_allowed_email_domains_are_accepted(client, email):
    response = client.post(reverse("signup"), _signup_data(email=email))
    assert response.status_code == 200
    assert "Use your @charlotte.edu or @uncc.edu email." in _errors(response, "email")
    assert not User.objects.exists()


@pytest.mark.django_db
def test_uncc_edu_is_allowed_too(client):
    assert client.post(reverse("signup"), _signup_data(email="x@uncc.edu")).status_code == 302


@pytest.mark.django_db
@override_settings(CAMPUS_EMAIL_DOMAINS=("example.edu",))
def test_the_allowed_domains_are_a_setting(client):
    refused = client.post(reverse("signup"), _signup_data(email="x@charlotte.edu"))
    assert "Use your @example.edu email." in _errors(refused, "email")
    assert client.post(reverse("signup"), _signup_data(email="x@example.edu")).status_code == 302


@pytest.mark.django_db
@pytest.mark.parametrize(
    "password, username",
    [
        ("short9pw!", "jkarr_1"),  # 9 characters: under the 10 minimum
        ("password12", "jkarr_1"),  # common
        ("1234567890", "jkarr_1"),  # all numeric
        ("jkarr_1jkarr", "jkarr_1"),  # too similar to the username
    ],
)
def test_weak_passwords_are_refused_and_create_nobody(client, password, username):
    response = client.post(
        reverse("signup"),
        _signup_data(username=username, password1=password, password2=password),
    )
    assert response.status_code == 200
    assert _errors(response, "password1")
    assert not User.objects.exists()


@pytest.mark.django_db
def test_mismatched_passwords_are_refused(client):
    response = client.post(reverse("signup"), _signup_data(password2=GOOD_PASSWORD + "x"))
    assert "The two passwords don't match." in _errors(response, "password2")
    assert not User.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "username, ok", [("ab", False), ("a-b-c", False), ("a" * 31, False), ("a" * 30, True)]
)
def test_username_rule(client, username, ok):
    response = client.post(reverse("signup"), _signup_data(username=username))
    if ok:
        assert response.status_code == 302
    else:
        assert "Use 3 to 30 letters, numbers or underscores." in _errors(response, "username")
        assert not User.objects.exists()


@pytest.mark.django_db
def test_middle_name_is_optional_and_stored(client):
    client.post(reverse("signup"), _signup_data(middle_name="Allen"))
    assert UserAccount.objects.get().middle_name == "Allen"


@pytest.mark.django_db
def test_signed_in_visitors_are_sent_to_their_profile(client):
    client.force_login(User.objects.create_user("already"))
    assert client.get(reverse("signup")).url == "/profile/"


@pytest.mark.django_db
def test_signup_page_ties_labels_and_explains_the_id(client):
    content = client.get(reverse("signup")).content.decode()
    for field in (
        "first_name",
        "last_name",
        "middle_name",
        "username",
        "email",
        "password1",
        "password2",
    ):
        assert f'for="id_{field}"' in content, field
        assert f'id="id_{field}"' in content, field
    assert "It is not your UNCC 49er ID." in content
    assert 'aria-describedby="id_username_helptext"' in content
    assert "Confirm your email" not in content
    assert "css/redesign.css" in content.split("</head>")[0]


@pytest.mark.django_db
def test_field_errors_are_tied_to_their_input(client):
    content = client.post(reverse("signup"), _signup_data(username="ab")).content.decode()
    assert 'aria-invalid="true"' in content
    assert 'aria-describedby="id_username_helptext id_username_error"' in content
    assert 'id="id_username_error"' in content


# --- Campus Compass ID allocation ------------------------------------------------


def _student(i):
    return create_student(
        first_name="Stu",
        last_name=f"Dent{i}",
        middle_name="",
        username=f"student_{i}",
        email=f"s{i}@uncc.edu",
        password=GOOD_PASSWORD,
    )


@pytest.mark.django_db
def test_twenty_sign_ups_in_a_row_get_twenty_consecutive_ids():
    ids = [_student(i).account.campus_id for i in range(20)]
    assert ids == list(range(CAMPUS_ID_START, CAMPUS_ID_START + 20))


@pytest.mark.django_db
def test_a_campus_id_clash_is_retried_once():
    """The race SQLite cannot reproduce with threads, forced deterministically:
    the first allocation returns an ID another request already took."""
    _student(0)  # holds 100001
    real = accounts.allocate_campus_id
    with mock.patch.object(
        accounts, "allocate_campus_id", side_effect=[CAMPUS_ID_START, real()]
    ) as allocate:
        user = _student(1)
    assert allocate.call_count == 2
    assert user.account.campus_id == CAMPUS_ID_START + 1
    assert User.objects.filter(username="student_1").count() == 1


@pytest.mark.django_db
def test_two_clashes_in_a_row_give_up_and_leave_nothing_behind():
    _student(0)
    with mock.patch.object(accounts, "allocate_campus_id", return_value=CAMPUS_ID_START):
        with pytest.raises(IntegrityError):
            _student(1)
    assert not User.objects.filter(username="student_1").exists()


@pytest.mark.django_db
def test_a_username_race_becomes_a_validation_error():
    User.objects.create_user("student_5")  # taken after the form's check
    with pytest.raises(ValidationError) as error:
        _student(5)
    assert error.value.messages == ["That username is taken."]


@pytest.mark.django_db
def test_account_for_creates_a_verified_row_once_with_the_next_id():
    _student(0)
    seeded = User.objects.create_user("test-0009")
    account = account_for(seeded)
    assert account.campus_id == CAMPUS_ID_START + 1
    assert account.email_verified is True
    assert account_for(seeded).pk == account.pk
    assert UserAccount.objects.filter(user=seeded).count() == 1


@pytest.mark.django_db
def test_account_for_retries_a_clash():
    _student(0)
    real = accounts.allocate_campus_id
    other = User.objects.create_user("admin_made")
    with mock.patch.object(accounts, "allocate_campus_id", side_effect=[CAMPUS_ID_START, real()]):
        account = account_for(other)
    assert account.campus_id == CAMPUS_ID_START + 1


@pytest.mark.skipif(connection.vendor != "postgresql", reason="real row locks need Postgres")
@pytest.mark.django_db(transaction=True)
def test_concurrent_sign_ups_get_different_ids_on_postgres():
    results, errors = [], []
    barrier = threading.Barrier(2)

    def sign_up(i):
        try:
            barrier.wait()
            results.append(_student(i).account.campus_id)
        except Exception as error:  # noqa: BLE001 - recorded and asserted below
            errors.append(error)
        finally:
            connection.close()

    threads = [threading.Thread(target=sign_up, args=(i,)) for i in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    assert len(set(results)) == 2


# --- migration backfill ------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_migration_backfills_ids_in_join_order_and_marks_them_verified():
    executor = MigrationExecutor(connection)
    executor.migrate([("resources", "0024_useraccount")])
    old_apps = executor.loader.project_state([("resources", "0024_useraccount")]).apps
    OldUser = old_apps.get_model("auth", "User")
    base = timezone.now() - datetime.timedelta(days=10)
    # Created out of join order on purpose: ids and date_joined disagree.
    third = OldUser.objects.create(username="third", date_joined=base + datetime.timedelta(days=3))
    first = OldUser.objects.create(username="first", date_joined=base + datetime.timedelta(days=1))
    second = OldUser.objects.create(
        username="second", date_joined=base + datetime.timedelta(days=2)
    )
    old_apps.get_model("resources", "UserAccount").objects.create(user_id=second.pk, bio="kept")

    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate([("resources", "0025_useraccount_campus_id")])

    rows = {
        a.user.username: a
        for a in UserAccount.objects.select_related("user").filter(
            user_id__in=[first.pk, second.pk, third.pk]
        )
    }
    assert [rows[name].campus_id for name in ("first", "second", "third")] == [
        100001,
        100002,
        100003,
    ]
    assert all(row.email_verified for row in rows.values())
    assert rows["second"].bio == "kept"

    # Backwards to 0024 works and forwards again.
    executor = MigrationExecutor(connection)
    executor.migrate([("resources", "0024_useraccount")])
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate(executor.loader.graph.leaf_nodes())


# --- log in ---------------------------------------------------------------------


@pytest.mark.django_db
def test_wrong_password_and_unknown_user_get_the_same_message(client):
    User.objects.create_user("knownuser", password=GOOD_PASSWORD)
    wrong = client.post(reverse("login"), {"username": "knownuser", "password": "nope-nope-1"})
    unknown = client.post(reverse("login"), {"username": "ghost", "password": "nope-nope-1"})
    for response in (wrong, unknown):
        assert response.status_code == 200
        errors = response.context["form"].non_field_errors()
        assert len(errors) == 1
        assert errors[0].startswith("Please enter a correct username and password")
    assert wrong.context["form"].non_field_errors() == unknown.context["form"].non_field_errors()


@pytest.mark.django_db
def test_log_in_page_copy_labels_sign_up_link_and_demo_line(client):
    content = client.get(reverse("login")).content.decode()
    assert '<h1 id="cc-login-heading">Log in</h1>' in content
    assert '<a class="cc-rd-link" href="/signup/">Create an account</a>' in content
    assert 'for="id_username"' in content and 'for="id_password"' in content
    assert "Demo accounts (fictional): test-0001, test-0002, test-0003." in content
    assert "Ask the team to reset it." in content
    assert "password_reset" not in content


@pytest.mark.django_db
def test_a_seeded_demo_user_still_logs_in_and_gets_an_id(client):
    from resources.seed_demo_data import TEST_ACCOUNT_PASSWORD

    call_command("seed_demo")
    response = client.post(
        reverse("login"), {"username": "test-0001", "password": TEST_ACCOUNT_PASSWORD}
    )
    assert response.status_code == 302
    profile = client.get(reverse("profile")).content.decode()
    account = UserAccount.objects.get(user__username="test-0001")
    assert f"Campus Compass ID {account.campus_id}" in profile
    assert account.email_verified is True
    assert "Test account" in profile


# --- per-IP limits ------------------------------------------------------------------


@pytest.mark.django_db
def test_ten_failed_log_ins_lock_that_ip_but_not_others(client):
    User.objects.create_user("lockme", password=GOOD_PASSWORD)
    for _ in range(10):
        assert (
            client.post(
                reverse("login"), {"username": "lockme", "password": "bad-pass-00"}
            ).status_code
            == 200
        )
    locked = client.post(reverse("login"), {"username": "lockme", "password": GOOD_PASSWORD})
    assert locked.status_code == 429
    assert (
        "Too many attempts from this network. Try again in 15 minutes." in locked.content.decode()
    )
    assert "_auth_user_id" not in client.session

    elsewhere = client.post(
        reverse("login"),
        {"username": "lockme", "password": GOOD_PASSWORD},
        REMOTE_ADDR="10.9.8.7",
    )
    assert elsewhere.status_code == 302
    # GETs are never limited.
    assert client.get(reverse("login")).status_code == 200


@pytest.mark.django_db
def test_successful_log_ins_are_not_counted(client):
    User.objects.create_user("goodlogin", password=GOOD_PASSWORD)
    for _ in range(12):
        response = client.post(
            reverse("login"), {"username": "goodlogin", "password": GOOD_PASSWORD}
        )
        assert response.status_code == 302
        client.logout()


@pytest.mark.django_db
def test_the_sixth_sign_up_in_an_hour_from_one_ip_is_refused(client):
    for i in range(5):
        client.post(reverse("signup"), _signup_data(username=f"u_{i}", email=f"u{i}@uncc.edu"))
        client.logout()
    sixth = client.post(reverse("signup"), _signup_data(username="u_6", email="u6@uncc.edu"))
    assert sixth.status_code == 429
    assert "Try again in 60 minutes." in sixth.content.decode()
    assert not User.objects.filter(username="u_6").exists()


def test_client_ip_prefers_the_first_forwarded_address():
    request = mock.Mock(
        META={"HTTP_X_FORWARDED_FOR": " 1.2.3.4 , 10.0.0.1", "REMOTE_ADDR": "9.9.9.9"}
    )
    assert client_ip(request) == "1.2.3.4"
    assert client_ip(mock.Mock(META={"REMOTE_ADDR": "9.9.9.9"})) == "9.9.9.9"

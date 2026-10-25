"""Phase 19h: sign-up, the Campus Compass ID, case-insensitive uniqueness, and the auth limits."""

import threading
from unittest import mock

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, connection, connections, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import Client, override_settings
from django.urls import reverse

from resources import accounts
from resources.auth_rate_limit import client_ip
from resources.models import CAMPUS_ID_START, CampusIdCounter, ProfileDetails

User = get_user_model()
GOOD_PASSWORD = "plum-tree-lantern-42"

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def fresh_state(settings):
    cache.clear()
    settings.TRUSTED_PROXY_HOPS = 0
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def signup_data(n=1, **overrides):
    data = {
        "first_name": "Ada",
        "last_name": "Lovelace",
        "middle_name": "",
        "username": f"ada_{n}",
        "email": f"ada{n}@charlotte.edu",
        "password1": GOOD_PASSWORD,
        "password2": GOOD_PASSWORD,
    }
    data.update(overrides)
    return data


# --- the happy path -----------------------------------------------------------------------------


def test_signup_creates_the_account_logs_in_and_shows_the_campus_id(client):
    response = client.post(
        reverse("signup"), signup_data(middle_name="Byron", email="Ada@UNCC.edu")
    )
    # Task 11: a new account lands on "Check your email" and is sent its confirmation link.
    assert response.status_code == 302 and response["Location"] == reverse("email_confirm_sent")
    user = User.objects.get(username="ada_1")
    assert user.email == "ada@uncc.edu"  # stored lowercase
    details = ProfileDetails.objects.get(user=user)
    assert (details.campus_id, details.middle_name, details.email_verified) == (
        CAMPUS_ID_START,
        "Byron",
        False,
    )
    page = client.get(reverse("profile")).content.decode()
    assert "Campus Compass ID" in page and str(CAMPUS_ID_START) in page


def test_ids_count_up_from_100001():
    ids = []
    for n in range(3):
        user = accounts.create_student(
            first_name="A",
            last_name="B",
            middle_name="",
            username=f"user_{n}",
            email=f"u{n}@uncc.edu",
            password=GOOD_PASSWORD,
        )
        ids.append(user.profile_details.campus_id)
    assert ids == [100001, 100002, 100003]


def test_a_signed_in_visitor_is_sent_to_the_profile(client):
    client.force_login(User.objects.create_user("already"))
    assert client.get(reverse("signup"))["Location"] == reverse("profile")


def test_the_pages_render_with_labels_and_links(client):
    for name in ("signup", "login"):
        page = client.get(reverse(name)).content.decode()
        assert 'for="id_username"' in page and 'for="id_password' in page
    assert reverse("signup") in client.get(reverse("login")).content.decode()
    assert reverse("login") in client.get(reverse("signup")).content.decode()


# --- concurrency ----------------------------------------------------------------------------------


def _signup_in_threads(count):
    """``count`` sign-ups at once, each from its own address so the sign-up limit is not in play."""
    barrier = threading.Barrier(count)
    results = [None] * count

    def run(i):
        try:
            http = Client(REMOTE_ADDR=f"10.0.0.{i + 1}")
            barrier.wait()
            results[i] = http.post(reverse("signup"), signup_data(i)).status_code
        except Exception as error:  # surfaced by the assert below, not swallowed
            results[i] = repr(error)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=run, args=(i,)) for i in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return results


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("count", [2, 12, 20])
def test_simultaneous_signups_all_succeed_with_distinct_ids(count):
    results = _signup_in_threads(count)
    assert results == [302] * count
    ids = sorted(ProfileDetails.objects.values_list("campus_id", flat=True))
    assert ids == list(range(CAMPUS_ID_START, CAMPUS_ID_START + count))
    assert CampusIdCounter.objects.get().next_value == CAMPUS_ID_START + count


# --- case-insensitive uniqueness ------------------------------------------------------------------


def test_the_database_refuses_a_username_that_differs_only_in_case():
    User.objects.create_user("Bob", "bob@uncc.edu")
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_user("bOB", "other@uncc.edu")


def test_the_database_refuses_an_email_that_differs_only_in_case():
    User.objects.create_user("one", "Same@uncc.edu")
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_user("two", "same@UNCC.edu")


def test_many_accounts_may_have_no_email():
    User.objects.create_user("a", "")
    User.objects.create_user("b", "")  # seeded and admin accounts have none
    assert User.objects.filter(email="").count() == 2


def test_the_form_says_so_for_a_name_or_email_taken_in_another_case(client):
    User.objects.create_user("Bob", "bob@uncc.edu")
    page = client.post(reverse("signup"), signup_data(username="BOB", email="x@uncc.edu"))
    assert "That username is taken." in page.content.decode()
    page = client.post(reverse("signup"), signup_data(username="new_one", email="BOB@uncc.edu"))
    assert "An account with that email already exists." in page.content.decode()


@pytest.mark.parametrize(
    "field, existing, submitted, message",
    [
        ("username", {"username": "Bob"}, {"username": "bob"}, "That username is taken."),
        (
            "email",
            {"username": "x1", "email": "bob@uncc.edu"},
            {"email": "BOB@uncc.edu"},
            "An account with that email already exists.",
        ),
    ],
)
def test_a_race_the_form_could_not_see_is_a_friendly_message_not_a_500(
    client, field, existing, submitted, message
):
    """The form's own check passes (we skip it), so only the database index can refuse."""
    User.objects.create_user(**existing)
    with mock.patch(
        f"resources.account_forms.SignupForm.clean_{field}",
        lambda self: (
            self.cleaned_data[field].lower() if field == "email" else self.cleaned_data[field]
        ),
    ):
        response = client.post(reverse("signup"), signup_data(**submitted))
    assert response.status_code == 200
    assert message in response.content.decode()
    assert User.objects.count() == 1  # nothing half-created
    assert ProfileDetails.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_the_same_username_in_different_case_at_once_makes_exactly_one_account():
    barrier = threading.Barrier(2)
    outcomes = []

    def run(name, n):
        try:
            barrier.wait()
            accounts.create_student(
                first_name="A",
                last_name="B",
                middle_name="",
                username=name,
                email=f"r{n}@uncc.edu",
                password=GOOD_PASSWORD,
            )
            outcomes.append("ok")
        except ValidationError as error:
            outcomes.append(error.messages[0])
        finally:
            connections.close_all()

    threads = [
        threading.Thread(target=run, args=(name, n)) for n, name in enumerate(["Race", "rACE"])
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(outcomes) == ["That username is taken.", "ok"]
    assert User.objects.count() == 1


# --- validation -----------------------------------------------------------------------------------


@pytest.mark.parametrize("email", ["a@charlotte.edu", "a@uncc.edu", "A@UNCC.EDU"])
def test_allowed_domains_are_accepted(client, email):
    assert client.post(reverse("signup"), signup_data(email=email)).status_code == 302


@pytest.mark.parametrize(
    "email",
    [
        "a@mail.charlotte.edu",  # a subdomain is not the domain
        "a@evilcharlotte.edu",
        "a@charlotte.edu.evil.com",
        "a@gmail.com",
        "a@uncc.edu.au",
    ],
)
def test_other_domains_and_subdomains_are_refused(client, email):
    response = client.post(reverse("signup"), signup_data(email=email))
    assert response.status_code == 200
    assert "Use your @charlotte.edu or @uncc.edu email." in response.content.decode()
    assert not User.objects.exists()


@override_settings(ALLOWED_EMAIL_DOMAINS=("example.edu",))
def test_the_domains_come_from_the_setting(client):
    assert client.post(reverse("signup"), signup_data(email="a@charlotte.edu")).status_code == 200
    assert client.post(reverse("signup"), signup_data(email="a@example.edu")).status_code == 302


@pytest.mark.parametrize("name", ["ab", "a" * 31, "has space", "dash-ed", "dot.ted", "émile", ""])
def test_bad_usernames_are_refused(client, name):
    response = client.post(reverse("signup"), signup_data(username=name))
    assert response.status_code == 200 and not User.objects.exists()


@pytest.mark.parametrize("name", ["abc", "a" * 30, "Under_score_9"])
def test_good_usernames_are_accepted(client, name):
    assert client.post(reverse("signup"), signup_data(username=name)).status_code == 302


@pytest.mark.parametrize(
    "password",
    ["short9abc", "password123", "1234567890123", "ada_1_ada_11"],
    ids=["nine chars", "common", "all digits", "like the username"],
)
def test_weak_passwords_are_refused_at_signup(client, password):
    response = client.post(
        reverse("signup"),
        signup_data(username="ada_1_ada_1", password1=password, password2=password),
    )
    assert response.status_code == 200 and not User.objects.exists()


def test_mismatched_passwords_are_refused(client):
    response = client.post(reverse("signup"), signup_data(password2="something-else-entirely"))
    assert "don&#x27;t match" in response.content.decode() and not User.objects.exists()


def test_the_shared_validators_also_require_ten_characters():
    with pytest.raises(ValidationError):
        validate_password("nine-char")
    validate_password("ten-chars!")


# --- log in ---------------------------------------------------------------------------------------


def test_login_says_the_same_thing_for_a_wrong_name_and_a_wrong_password(client):
    User.objects.create_user("real_user", "r@uncc.edu", GOOD_PASSWORD)
    wrong_name = client.post(reverse("login"), {"username": "nobody", "password": "x" * 12})
    wrong_pass = client.post(reverse("login"), {"username": "real_user", "password": "x" * 12})

    def error_text(response):
        content = response.content.decode()
        start = content.index('class="errorlist')
        return content[start : content.index("</ul>", start)]

    assert error_text(wrong_name) == error_text(wrong_pass)
    assert "nobody" not in error_text(wrong_name)


def test_login_and_logout_still_work(client):
    User.objects.create_user("real_user", "r@uncc.edu", GOOD_PASSWORD)
    response = client.post(reverse("login"), {"username": "real_user", "password": GOOD_PASSWORD})
    assert response.status_code == 302
    assert client.post(reverse("logout")).status_code == 302
    assert "_auth_user_id" not in client.session


# --- the rate limits and the spoofing rules -------------------------------------------------------


def failing_login(client, **meta):
    return client.post(reverse("login"), {"username": "nobody", "password": "x" * 12}, **meta)


def test_ten_failed_logins_lock_the_address_even_for_the_right_password():
    User.objects.create_user("real_user", "r@uncc.edu", GOOD_PASSWORD)
    http = Client(REMOTE_ADDR="198.51.100.7")
    for _ in range(10):
        assert failing_login(http).status_code == 200
    blocked = http.post(reverse("login"), {"username": "real_user", "password": GOOD_PASSWORD})
    assert blocked.status_code == 429 and "Too many attempts" in blocked.content.decode()


def test_signups_are_limited_to_five_an_hour_per_address():
    http = Client(REMOTE_ADDR="198.51.100.8")
    codes = [http.post(reverse("signup"), signup_data(n)).status_code for n in range(7)]
    # The first success logs the client in, so later posts redirect; count rate-limit hits only.
    assert codes[:1] == [302] and 429 in codes


def test_without_a_proxy_the_header_is_ignored(settings):
    settings.TRUSTED_PROXY_HOPS = 0
    http = Client(REMOTE_ADDR="198.51.100.9")
    for n in range(10):
        failing_login(http, HTTP_X_FORWARDED_FOR=f"203.0.113.{n}")  # rotating fake addresses
    assert failing_login(http, HTTP_X_FORWARDED_FOR="203.0.113.99").status_code == 429


def test_behind_one_proxy_rotating_the_clients_own_entries_does_not_bypass(settings):
    settings.TRUSTED_PROXY_HOPS = 1
    http = Client(REMOTE_ADDR="10.1.1.1")  # the proxy
    # The proxy appends the real client address (192.0.2.50) after whatever the client sent.
    for n in range(10):
        failing_login(http, HTTP_X_FORWARDED_FOR=f"203.0.113.{n}, 192.0.2.50")
    blocked = failing_login(http, HTTP_X_FORWARDED_FOR="203.0.113.200, 192.0.2.50")
    assert blocked.status_code == 429


def test_a_forged_victim_address_never_locks_the_victim_out(settings):
    settings.TRUSTED_PROXY_HOPS = 1
    User.objects.create_user("victim", "v@uncc.edu", GOOD_PASSWORD)
    proxy = Client(REMOTE_ADDR="10.1.1.1")
    for _ in range(12):  # the attacker claims to be the victim; the proxy adds the attacker's own
        failing_login(proxy, HTTP_X_FORWARDED_FOR="192.0.2.77, 192.0.2.66")
    victim = proxy.post(
        reverse("login"),
        {"username": "victim", "password": GOOD_PASSWORD},
        HTTP_X_FORWARDED_FOR="192.0.2.77",  # the proxy writes the victim's real address
    )
    assert victim.status_code == 302


@pytest.mark.parametrize(
    "hops, header, remote, expected",
    [
        (0, "1.1.1.1", "9.9.9.9", "9.9.9.9"),
        (1, "1.1.1.1, 2.2.2.2", "9.9.9.9", "2.2.2.2"),
        (2, "1.1.1.1, 2.2.2.2, 3.3.3.3", "9.9.9.9", "2.2.2.2"),
        (2, "3.3.3.3", "9.9.9.9", "9.9.9.9"),  # shorter than our proxies: not from us
        (1, "", "9.9.9.9", "9.9.9.9"),
    ],
)
def test_client_ip(settings, hops, header, remote, expected):
    settings.TRUSTED_PROXY_HOPS = hops
    request = mock.Mock(META={"HTTP_X_FORWARDED_FOR": header, "REMOTE_ADDR": remote})
    assert client_ip(request) == expected


# --- every user has a row -------------------------------------------------------------------------


def test_any_new_user_gets_a_row_and_an_id(monkeypatch):
    first = User.objects.create_user("plain")
    second = User.objects.create_superuser("boss", "boss@uncc.edu", GOOD_PASSWORD)
    rows = ProfileDetails.objects.order_by("campus_id")
    assert [r.user_id for r in rows] == [first.pk, second.pk]
    assert all(r.email_verified for r in rows)  # not made through sign-up


def test_createsuperuser_gets_a_row(monkeypatch):
    monkeypatch.setenv("DJANGO_SUPERUSER_PASSWORD", GOOD_PASSWORD)
    call_command("createsuperuser", "--noinput", username="root_user", email="root@uncc.edu")
    user = User.objects.get(username="root_user")
    assert user.profile_details.campus_id >= CAMPUS_ID_START


def test_the_seed_gives_every_account_a_row_and_a_second_run_changes_nothing():
    call_command("seed_demo", "--full", verbosity=0)
    first = {r.user_id: r.campus_id for r in ProfileDetails.objects.all()}
    assert set(first) == set(User.objects.values_list("pk", flat=True)) and first
    call_command("seed_demo", "--full", verbosity=0)
    assert {r.user_id: r.campus_id for r in ProfileDetails.objects.all()} == first
    assert len(set(first.values())) == len(first)


def test_a_user_whose_row_is_missing_gets_one_on_demand():
    user = User.objects.create_user("legacy")
    ProfileDetails.objects.filter(user=user).delete()
    assert accounts.profile_for(user).campus_id is not None
    assert accounts.profile_for(user).pk == accounts.profile_for(user).pk
    assert ProfileDetails.objects.filter(user=user).count() == 1


# --- the migration --------------------------------------------------------------------------------


def _migrate_to(target):
    executor = MigrationExecutor(connection)
    executor.migrate([("resources", target)] if target else executor.loader.graph.leaf_nodes())
    return (
        MigrationExecutor(connection)
        .loader.project_state(
            [("resources", target)] if target else executor.loader.graph.leaf_nodes()
        )
        .apps
    )


@pytest.mark.django_db(transaction=True)
def test_migration_0026_backfills_in_join_order_and_reverses():
    from datetime import timedelta

    from django.utils import timezone

    latest = MigrationExecutor(connection).loader.graph.leaf_nodes()
    try:
        old = _migrate_to("0025_profiledetails")
        OldUser = old.get_model("auth", "User")
        OldDetails = old.get_model("resources", "ProfileDetails")
        now = timezone.now()
        # Created out of order on purpose: the numbers must follow date_joined, not the pk.
        for name, days_ago in [("third", 1), ("first", 30), ("second", 10)]:
            OldUser.objects.create(username=name, date_joined=now - timedelta(days=days_ago))
        OldDetails.objects.create(user=OldUser.objects.get(username="second"), bio="kept")

        new = _migrate_to("0026_accounts_campus_id")
        Details = new.get_model("resources", "ProfileDetails")
        rows = {d.user.username: d for d in Details.objects.select_related("user")}
        assert {n: rows[n].campus_id for n in rows} == {
            "first": 100001,
            "second": 100002,
            "third": 100003,
        }
        assert all(d.email_verified for d in rows.values())
        assert rows["second"].bio == "kept"  # an existing row is filled in, not replaced
        assert new.get_model("resources", "CampusIdCounter").objects.get().next_value == 100004

        # The indexes exist now ...
        with connection.cursor() as cursor:
            cursor.execute("SELECT indexname FROM pg_indexes WHERE tablename = 'auth_user'")
            assert {"auth_user_username_lower_uniq", "auth_user_email_lower_uniq"} <= {
                r[0] for r in cursor.fetchall()
            }

        # ... and a reverse migration removes them cleanly.
        _migrate_to("0025_profiledetails")
        with connection.cursor() as cursor:
            cursor.execute("SELECT indexname FROM pg_indexes WHERE tablename = 'auth_user'")
            assert not {r[0] for r in cursor.fetchall()} & {
                "auth_user_username_lower_uniq",
                "auth_user_email_lower_uniq",
            }
    finally:
        MigrationExecutor(connection).migrate(latest)

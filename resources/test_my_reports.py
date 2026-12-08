"""My reports, status notifications, reopening, "Report again" and the staff status buttons."""

import threading
from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connection
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from resources.models import Building, Notification, Report, ReportVoice
from resources.report_issues import known_issues
from resources.reports import change_status

pytestmark = pytest.mark.django_db

OPEN, IN_PROGRESS = Report.Status.OPEN, Report.Status.IN_PROGRESS
RESOLVED, DISMISSED = Report.Status.RESOLVED, Report.Status.DISMISSED


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def _user(name, **extra):
    return get_user_model().objects.create_user(name, password="pw-for-tests-1", **extra)


def _building(name="Atkins"):
    return Building.objects.create(name=name, latitude=Decimal("35.3"), longitude=Decimal("-80.7"))


@pytest.fixture
def author():
    return _user("author")


@pytest.fixture
def voter():
    return _user("voter")


@pytest.fixture
def staff():
    return _user("staffer-name", is_staff=True, is_superuser=True)


@pytest.fixture
def report(author, voter):
    row = Report.objects.create(
        user=author,
        target_type="building",
        target_id=_building().pk,
        title="Elevator out of service",
        issue_type=Report.IssueType.CLOSED_OR_BROKEN,
        description="Private detail from the author.",
    )
    ReportVoice.objects.create(report=row, user=voter)
    return row


def _fixed(report, staff, *, ago=timedelta()):
    change_status(report, RESOLVED, actor=staff, now=timezone.now() - ago)
    return report


def _as(user):
    client = Client()
    client.force_login(user)
    return client


def _page(user, **params):
    return _as(user).get(reverse("my_reports"), params).content.decode()


# --- the rules and the notifications ---------------------------------------------------------


@pytest.mark.parametrize("note", ["", "   "])
def test_closing_needs_a_note(report, staff, note):
    with pytest.raises(ValidationError, match="why"):
        change_status(report, DISMISSED, actor=staff, note=note)
    report.refresh_from_db()
    assert report.status == OPEN and not Notification.objects.exists()


def test_each_change_notifies_everyone_behind_it_once_without_the_staff_name(
    report, staff, author, voter
):
    change_status(report, IN_PROGRESS, actor=staff, note="Part ordered.")
    sent = {n.user: n for n in Notification.objects.all()}
    assert Notification.objects.count() == 2 and set(sent) == {author, voter}
    assert sent[voter].message == (
        'Your report "Elevator out of service" is now In progress. Note: Part ordered.'
    )
    assert sent[voter].link_url == reverse("my_reports")
    change_status(report, RESOLVED, actor=staff)
    assert Notification.objects.count() == 4
    assert not Notification.objects.filter(message__icontains="staffer").exists()


def test_a_refused_change_notifies_nobody(report, staff):
    with pytest.raises(ValidationError):
        change_status(report, OPEN, actor=staff)
    assert not Notification.objects.exists()


# --- My reports ------------------------------------------------------------------------------


def test_the_page_shows_my_reports_and_voices_with_their_status(report, staff, author, voter):
    change_status(report, IN_PROGRESS, actor=staff, note="Part ordered.")
    for user in (author, voter):
        page = _page(user)
        assert "Elevator out of service" in page and "Atkins" in page
        assert "Part ordered." in page and "In progress since" in page
        assert "you and 1 other" in page
        assert "staffer" not in page


def test_newest_change_comes_first_and_the_filters_work(report, staff, author):
    newer = Report.objects.create(
        user=author, target_type="building", target_id=report.target_id, title="Newer one"
    )
    page = _page(author)
    assert page.index("Newer one") < page.index("Elevator out of service")
    _fixed(report, staff)
    page = _page(author)
    assert page.index("Elevator out of service") < page.index("Newer one")
    assert "Newer one" not in _page(author, show="closed")
    assert "Elevator out of service" not in _page(author, show="active")
    assert newer.title in _page(author, show="nonsense")


def test_another_student_sees_nothing_and_cannot_reopen(report, staff):
    _fixed(report, staff)
    stranger = _user("stranger")
    assert "Elevator out of service" not in _page(stranger)
    response = _as(stranger).post(reverse("report_reopen", args=[report.pk]))
    assert response.status_code == 404
    report.refresh_from_db()
    assert report.status == RESOLVED


def test_a_report_from_before_titles_were_public_shows_to_its_owner_only(
    report, author, voter, settings
):
    settings.REPORTS_PUBLIC_FROM = timezone.now() + timedelta(days=1)
    assert "Elevator out of service" in _page(author)
    assert "Elevator out of service" not in _page(voter)


def test_the_page_needs_login_and_profile_links_to_it(client, author):
    response = client.get(reverse("my_reports"))
    assert response.status_code == 302 and "/accounts/login/" in response["Location"]
    profile = _as(author).get(reverse("profile")).content.decode()
    assert f'href="{reverse("my_reports")}"' in profile


# --- reopening -------------------------------------------------------------------------------


def test_reopening_inside_the_window_once(report, staff, voter):
    _fixed(report, staff, ago=timedelta(days=2, hours=1))
    assert "Still broken? Reopen · 5 days left" in _page(voter)
    Notification.objects.all().delete()
    client = _as(voter)
    url = reverse("report_reopen", args=[report.pk])
    first = client.post(url, follow=True)
    second = client.post(url, follow=True)
    assert "Reopened." in first.content.decode()
    assert "already open again" in second.content.decode()
    report.refresh_from_db()
    assert (report.status, report.reopened_count, report.status_note, report.fixed_at) == (
        OPEN,
        1,
        "",
        None,
    )
    assert not Notification.objects.exists()
    assert [row["title"] for row in known_issues("building", report.target_id)] == [report.title]


def test_after_the_window_there_is_no_reopening_for_students_but_there_is_for_staff(
    report, staff, author
):
    _fixed(report, staff, ago=timedelta(days=7, minutes=1))
    page = _page(author)
    assert "Report again" in page and "Still broken?" not in page
    response = _as(author).post(reverse("report_reopen", args=[report.pk]), follow=True)
    assert "can&#x27;t be reopened" in response.content.decode()
    report.refresh_from_db()
    assert report.status == RESOLVED
    change_status(report, OPEN, actor=staff)
    assert report.status == OPEN


def test_reopening_needs_login_post_and_a_csrf_token(client, report, staff, author):
    _fixed(report, staff)
    url = reverse("report_reopen", args=[report.pk])
    response = client.post(url)
    assert response.status_code == 302 and "/accounts/login/" in response["Location"]
    assert _as(author).get(url).status_code == 405
    strict = Client(enforce_csrf_checks=True)
    strict.force_login(author)
    assert strict.post(url).status_code == 403
    report.refresh_from_db()
    assert report.status == RESOLVED


def test_a_closed_report_cannot_be_reopened(report, staff, author):
    change_status(report, DISMISSED, actor=staff, note="Not a fault.")
    response = _as(author).post(reverse("report_reopen", args=[report.pk]), follow=True)
    assert "cannot be changed to open" in response.content.decode()


def test_a_fix_drops_off_the_known_issues_after_the_visible_days(report, staff):
    _fixed(report, staff, ago=timedelta(days=2))
    assert known_issues("building", report.target_id)
    Report.objects.filter(pk=report.pk).update(fixed_at=timezone.now() - timedelta(days=4))
    assert not known_issues("building", report.target_id)


# --- report again ----------------------------------------------------------------------------


def _again(user, report):
    return _as(user).get(reverse("report_new"), {"again": report.pk}).content.decode()


def test_report_again_prefills_and_links_without_touching_the_old_report(report, staff, author):
    _fixed(report, staff, ago=timedelta(days=30))
    page = _again(author, report)
    assert 'value="Elevator out of service"' in page
    assert "Private detail from the author." in page
    assert "Previously reported and fixed" in page
    assert f'name="previous" value="{report.pk}"' in page
    before = Report.objects.values().get(pk=report.pk)
    response = _as(author).post(
        reverse("report_new"),
        {
            "target": f"building:{report.target_id}",
            "issue_type": report.issue_type,
            "title": report.title,
            "previous": report.pk,
        },
    )
    assert response.status_code == 302
    new = Report.objects.exclude(pk=report.pk).get()
    assert new.previous_report == report
    assert Report.objects.values().get(pk=report.pk) == before


def test_a_voice_holder_is_not_given_the_authors_description(report, staff, voter):
    _fixed(report, staff, ago=timedelta(days=30))
    page = _again(voter, report)
    assert 'value="Elevator out of service"' in page
    assert "Private detail" not in page


@pytest.mark.parametrize("who,age", [("stranger", 30), ("author", 1)])
def test_report_again_is_ignored_for_strangers_and_inside_the_window(
    report, staff, author, who, age
):
    _fixed(report, staff, ago=timedelta(days=age))
    user = author if who == "author" else _user("stranger")
    page = _again(user, report)
    assert "Previously reported" not in page and "Elevator out of service" not in page


def test_no_link_when_the_student_picks_another_place(report, staff, author):
    _fixed(report, staff, ago=timedelta(days=30))
    other = _building("Cone")
    _as(author).post(
        reverse("report_new"),
        {
            "target": f"building:{other.pk}",
            "issue_type": report.issue_type,
            "title": "Elevator again",
            "previous": report.pk,
        },
    )
    assert Report.objects.get(title="Elevator again").previous_report is None


# --- the staff view --------------------------------------------------------------------------


def _admin_url(report):
    return reverse("admin:resources_report_change", args=[report.pk])


def _admin_post(client, report, **extra):
    report.refresh_from_db()
    data = {
        "user": report.user_id,
        "target_type": report.target_type,
        "target_id": report.target_id,
        "title": report.title,
        "issue_type": report.issue_type,
        "description": report.description,
        "previous_report": "",
        "voices-TOTAL_FORMS": "0",
        "voices-INITIAL_FORMS": "0",
    }
    return client.post(_admin_url(report), {**data, **extra})


@pytest.mark.parametrize(
    "status,offered",
    [
        (OPEN, ["in_progress", "resolved", "dismissed"]),
        (IN_PROGRESS, ["open", "resolved", "dismissed"]),
        (RESOLVED, ["open"]),
        (DISMISSED, []),
    ],
)
def test_staff_are_offered_only_the_allowed_changes(report, staff, status, offered):
    Report.objects.filter(pk=report.pk).update(status=status)
    page = _as(staff).get(_admin_url(report)).content.decode()
    shown = [s for s in Report.Status.values if f'name="_transition" value="{s}"' in page]
    assert sorted(shown) == sorted(offered)
    assert 'name="status"' not in page


def test_a_staff_button_changes_the_status_records_who_and_notifies(report, staff):
    client = _as(staff)
    response = _admin_post(client, report, _transition=RESOLVED, transition_note="Fixed it.")
    assert response.status_code == 302
    report.refresh_from_db()
    assert (report.status, report.status_note, report.resolved_by) == (
        RESOLVED,
        "Fixed it.",
        staff,
    )
    assert Notification.objects.count() == 2


def test_closing_without_a_note_is_refused_on_the_page(report, staff):
    response = _admin_post(_as(staff), report, _transition=DISMISSED, transition_note="")
    assert response.status_code == 200
    assert "saying why" in response.content.decode()
    report.refresh_from_db()
    assert report.status == OPEN


def test_saving_other_fields_changes_no_status_and_notifies_nobody(report, staff):
    assert _admin_post(_as(staff), report, title="Lift out", _save="Save").status_code == 302
    report.refresh_from_db()
    assert (report.title, report.status) == ("Lift out", OPEN)
    assert not Notification.objects.exists()


def test_the_staff_list_says_what_has_history(report, staff, author):
    Report.objects.filter(pk=report.pk).update(reopened_count=2)
    Report.objects.create(
        user=author,
        target_type="building",
        target_id=report.target_id,
        title="Again",
        previous_report=report,
    )
    page = _as(staff).get(reverse("admin:resources_report_changelist")).content.decode()
    assert "Reopened 2 times" in page and "Follow-up to an earlier report" in page


@pytest.mark.django_db(transaction=True)
def test_two_staff_changing_at_once_leave_one_consistent_result(report, staff):
    other = _user("second-staff", is_staff=True)
    start = threading.Barrier(2)
    outcomes = []

    def act(actor, new, note):
        try:
            copy = Report.objects.get(pk=report.pk)
            start.wait(timeout=10)
            change_status(copy, new, actor=actor, note=note)
            outcomes.append(new)
        except ValidationError:
            outcomes.append("refused")
        finally:
            connection.close()

    threads = [
        threading.Thread(target=act, args=(staff, RESOLVED, "Done.")),
        threading.Thread(target=act, args=(other, DISMISSED, "Not a fault.")),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    # From open both are allowed, but neither from the other, so exactly one lands.
    assert len(outcomes) == 2 and outcomes.count("refused") == 1
    report.refresh_from_db()
    winner = next(o for o in outcomes if o != "refused")
    assert report.status == winner
    assert report.resolved_by == (staff if winner == RESOLVED else None)
    assert bool(report.fixed_at) == (winner == RESOLVED)
    assert Notification.objects.count() == 2


# --- live updates ----------------------------------------------------------------------------


def _updates(client, since):
    return client.get(reverse("my_report_updates"), {"since": since.isoformat()})


def test_updates_return_only_my_changed_reports(report, staff, voter):
    Report.objects.create(
        user=voter, target_type="building", target_id=report.target_id, title="Untouched"
    )
    theirs = Report.objects.create(
        user=_user("stranger"), target_type="building", target_id=report.target_id, title="Theirs"
    )
    start = timezone.now()
    client = _as(voter)
    assert _updates(client, start).json()["reports"] == []
    change_status(report, IN_PROGRESS, actor=staff)
    change_status(theirs, IN_PROGRESS, actor=staff)
    data = _updates(client, start).json()
    assert [row["id"] for row in data["reports"]] == [report.pk]
    assert "In progress" in data["reports"][0]["html"]
    assert "staffer" not in data["reports"][0]["html"] and data["since"]
    assert _updates(client, timezone.now()).json()["reports"] == []


def test_updates_need_login(client):
    assert _updates(client, timezone.now()).status_code == 401


@pytest.mark.parametrize("since", ["", "soon", "2026-13-01T00:00:00+00:00", "2026-12-01T00:00:00"])
def test_updates_refuse_a_bad_time(author, since):
    response = _as(author).get(reverse("my_report_updates"), {"since": since})
    assert response.status_code == 400

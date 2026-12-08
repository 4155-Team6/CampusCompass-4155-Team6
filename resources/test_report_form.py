"""The report form's duplicate check, "add my voice", the hourly limit, the known issues card and
the map's known-issue counts."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.db.migrations.recorder import MigrationRecorder
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from resources.models import Building, ParkingFacility, Report, ReportVoice, Resource
from resources.report_issues import title_words
from resources.views import map_payload

pytestmark = pytest.mark.django_db

BROKEN = Report.IssueType.CLOSED_OR_BROKEN
OPEN, IN_PROGRESS = Report.Status.OPEN, Report.Status.IN_PROGRESS
RESOLVED, DISMISSED = Report.Status.RESOLVED, Report.Status.DISMISSED


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def _user(name="viewer"):
    return get_user_model().objects.create_user(name, password="pw-for-tests-1")


def _building(name="Atkins"):
    return Building.objects.create(name=name, latitude=Decimal("35.3"), longitude=Decimal("-80.7"))


def _report(building, title, *, status=OPEN, user=None, kind="building", **fields):
    report = Report.objects.create(
        user=user, target_type=kind, target_id=building.pk, title=title, **fields
    )
    Report.objects.filter(pk=report.pk).update(status=status)
    report.refresh_from_db()
    return report


@pytest.fixture
def student(client):
    user = _user()
    client.force_login(user)
    return user


def _post(client, building, title="Elevator is broken", **extra):
    data = {"target": f"building:{building.pk}", "issue_type": BROKEN, "title": title}
    return client.post(reverse("report_new"), {**data, **extra})


# --- the form -------------------------------------------------------------------------------


@pytest.mark.parametrize("title", ["", "    ", "x" * 81])
def test_a_blank_or_long_title_is_refused(client, student, title):
    response = _post(client, _building(), title=title)
    assert response.status_code == 200 and 'class="errorlist"' in response.content.decode()
    assert not Report.objects.exists()


def test_a_report_needs_no_description_and_its_title_is_tidied(client, student):
    response = _post(client, _building(), title="  Elevator   is  broken ")
    assert response.status_code == 302
    report = Report.objects.get()
    assert (report.title, report.description, report.issue_type) == (
        "Elevator is broken",
        "",
        BROKEN,
    )
    assert report.voice_count() == 1


def test_an_issue_type_is_required(client, student):
    building = _building()
    response = _post(client, building, issue_type="")
    assert "Choose what kind of problem it is." in response.content.decode()
    assert not Report.objects.exists()


# --- duplicates -----------------------------------------------------------------------------


def test_a_similar_open_report_is_offered_instead_of_saving(client, student):
    building = _building()
    existing = _report(building, "Elevator stuck on floor 2", user=_user("author-name"))
    content = _post(client, building).content.decode()
    assert "This looks already reported" in content and existing.title in content
    assert f'action="{reverse("report_voice", args=[existing.pk])}"' in content
    assert "This is different, continue" in content and "Send report" not in content
    assert "author-name" not in content
    assert Report.objects.count() == 1 and ReportVoice.objects.count() == 1


@pytest.mark.parametrize("status", [DISMISSED, RESOLVED])
def test_closed_and_fixed_reports_are_not_offered(client, student, status):
    building = _building()
    _report(building, "Elevator broken", status=status)
    assert _post(client, building).status_code == 302


def test_a_report_the_student_already_has_a_voice_on_is_not_offered(client, student):
    building = _building()
    ReportVoice.objects.create(report=_report(building, "Elevator broken"), user=student)
    assert _post(client, building).status_code == 302


def test_other_places_and_unrelated_titles_are_not_offered(client, student):
    building = _building()
    _report(_building("Cone"), "Elevator broken")
    _report(building, "Water fountain leaking")
    _report(building, "Problem: Atkins")
    assert _post(client, building, title="Elevator at Atkins is out").status_code == 302


def test_the_same_issue_type_ranks_first_then_shared_words_and_only_three(client, student):
    building = _building()
    other = Report.IssueType.WRONG_INFORMATION
    two_words = _report(building, "North elevator door", issue_type=other)
    same_type = _report(building, "Elevator noise", issue_type=BROKEN)
    one_word = _report(building, "Elevator sign", issue_type=other)
    _report(building, "Elevator smell", issue_type=other, status=IN_PROGRESS)
    content = _post(client, building, title="Elevator door").content.decode()
    offered = content[content.index("cc-similar") : content.index("This is different")]
    assert offered.count("<li") == 3
    assert offered.index(same_type.title) < offered.index(two_words.title)
    assert one_word.title not in offered or offered.index(two_words.title) < offered.index(
        one_word.title
    )


def test_words_ignore_case_punctuation_and_stopwords():
    assert title_words("The ELEVATOR isn't working!") == {"elevator", "working"}


def test_this_is_different_creates_the_report(client, student):
    building = _building()
    _report(building, "Elevator broken")
    assert _post(client, building, different="1").status_code == 302
    assert Report.objects.count() == 2


# --- add my voice ---------------------------------------------------------------------------


def _voice(client, report, **kwargs):
    return client.post(reverse("report_voice", args=[report.pk]), **kwargs)


def test_adding_a_voice_twice_makes_one_and_returns_to_the_place(client, student):
    building = _building()
    report = _report(building, "Elevator broken")
    first = _voice(client, report, follow=True)
    second = _voice(client, report, follow=True)
    page = reverse("building_detail", args=[building.pk])
    assert first.redirect_chain[0][0] == f"{page}?tab=reports#known-issues"
    assert "Added your voice" in first.content.decode()
    assert "already added your voice" in second.content.decode()
    assert report.voice_count() == 1


def test_adding_a_voice_needs_login_post_and_a_csrf_token(client):
    report = _report(_building(), "Elevator broken")
    response = _voice(client, report)
    assert response.status_code == 302 and "/accounts/login/" in response["Location"]
    user = _user()
    client.force_login(user)
    assert client.get(reverse("report_voice", args=[report.pk])).status_code == 405
    strict = Client(enforce_csrf_checks=True)
    strict.force_login(user)
    assert _voice(strict, report).status_code == 403
    assert report.voice_count() == 0


@pytest.mark.parametrize("status", [DISMISSED, RESOLVED])
def test_no_voice_on_a_fixed_or_closed_report(client, student, status):
    report = _report(_building(), "Elevator broken", status=status)
    response = _voice(client, report, follow=True)
    assert "no longer open" in response.content.decode()
    assert report.voice_count() == 0


def test_no_voice_on_an_announcement_report(client, student):
    report = Report.objects.create(target_type="announcement", target_id=1, title="Spam")
    assert _voice(client, report).status_code == 404


# --- hourly limit ---------------------------------------------------------------------------


def test_the_sixth_report_in_an_hour_is_refused_then_allowed_later(client, student):
    building = _building()
    for n in range(5):
        assert _post(client, building, title=f"Thing{n}", different="1").status_code == 302
    response = _post(client, building, title="Thing6", different="1")
    assert "You&#x27;ve sent 5 reports in the last hour" in response.content.decode()
    assert Report.objects.count() == 5
    Report.objects.update(created_at=timezone.now() - timedelta(hours=1, minutes=1))
    assert _post(client, building, title="Thing6", different="1").status_code == 302


def test_the_hourly_limit_follows_the_setting(client, student, settings):
    settings.REPORT_MAX_PER_HOUR = 1
    building = _building()
    _post(client, building)
    assert _post(client, building, different="1").status_code == 200


# --- known issues ---------------------------------------------------------------------------


@pytest.mark.parametrize("kind", ["building", "resource"])
def test_known_issues_are_ordered_counted_and_anonymous(client, kind):
    place = _building()
    if kind == "resource":
        place = Resource.objects.create(
            name="Lounge", latitude=Decimal("35.3"), longitude=Decimal("-80.7")
        )
    now = timezone.now()
    reported = _report(place, "Reported one", kind=kind, user=_user("secret-author"))
    ReportVoice.objects.create(report=reported, user=_user("secret-voice"))
    _report(place, "Working one", kind=kind, status=IN_PROGRESS, status_note="Part ordered.")
    fixed = _report(place, "Fixed one", kind=kind, status=RESOLVED)
    old = _report(place, "Old fix", kind=kind, status=RESOLVED)
    _report(place, "Closed one", kind=kind, status=DISMISSED)
    Report.objects.filter(pk=fixed.pk).update(fixed_at=now - timedelta(days=1))
    Report.objects.filter(pk=old.pk).update(fixed_at=now - timedelta(days=4))

    url = reverse(f"{kind}_detail", args=[place.pk])
    content = client.get(url, {"tab": "reports"}).content.decode()
    card = content[content.index('id="known-issues"') : content.index("Report a different problem")]
    assert card.index("Working one") < card.index("Reported one") < card.index("Fixed one")
    assert "Old fix" not in content and "Closed one" not in content
    assert "2 students reported" in card and "Part ordered." in card
    weekday = f"{timezone.localtime(now - timedelta(days=1)):%A}"
    assert f"Fixed {weekday}" in card
    assert "secret-author" not in content and "secret-voice" not in content
    assert f"target_type={kind}&amp;target_id={place.pk}" in content
    assert "2 known issues</a>" in content


def test_a_place_with_no_issues_has_no_chip(client):
    building = _building()
    content = client.get(
        reverse("building_detail", args=[building.pk]), {"tab": "reports"}
    ).content.decode()
    assert "No known issues at Atkins" in content and "cc-issue-chip" not in content


# --- map and search -------------------------------------------------------------------------


def _place_set(n):
    coords = {"latitude": Decimal("35.3"), "longitude": Decimal("-80.7")}
    building = _building(f"B{n}")
    resource = Resource.objects.create(name=f"R{n}", **coords)
    parking = ParkingFacility.objects.create(name=f"P{n}", **coords)
    for kind, place in (("building", building), ("resource", resource), ("parking", parking)):
        _report(place, "One", kind=kind)
        _report(place, "Two", kind=kind, status=IN_PROGRESS)
        _report(place, "Done", kind=kind, status=RESOLVED)
    return building


def test_map_counts_open_issues_without_a_query_per_place():
    _place_set(1)
    with CaptureQueriesContext(connection) as one:
        payload = map_payload()
    for key in ("buildings", "resources", "parking"):
        assert [row["known_issues"] for row in payload[key]] == [2]
    for n in range(2, 6):
        _place_set(n)
    _building("Quiet")
    with CaptureQueriesContext(connection) as many:
        payload = map_payload()
    assert len(many) == len(one)
    assert {row["name"]: row["known_issues"] for row in payload["buildings"]}["Quiet"] == 0


def test_the_search_list_shows_the_chip_only_when_there_are_issues(client):
    _place_set(1)
    _building("Quiet")
    content = client.get(reverse("map"), {"q": "B1"}).content.decode()
    assert "2 known issues</span>" in content
    assert (
        "known issue"
        not in client.get(reverse("map"), {"q": "Quiet"})
        .content.decode()
        .split('class="cc-fallback"')[1]
        .split("cc-map-data")[0]
    )


# --- live suggestions -----------------------------------------------------------------------


def test_suggestions_need_login(client):
    response = client.get(reverse("report_suggest"))
    assert response.status_code == 302 and "/accounts/login/" in response["Location"]


def test_suggestions_return_similar_reports_without_names(client, student):
    building = _building()
    report = _report(building, "Elevator broken", user=_user("author-name"))
    response = client.get(
        reverse("report_suggest"),
        {"target": f"building:{building.pk}", "issue_type": BROKEN, "title": "elevator"},
    )
    assert response.json() == {
        "results": [
            {
                "title": "Elevator broken",
                "students": 1,
                "status_label": "Reported",
                "voice_url": reverse("report_voice", args=[report.pk]),
            }
        ]
    }


@pytest.mark.parametrize("target", ["", "building:999999", "club:1"])
def test_suggestions_refuse_an_unknown_place(client, student, target):
    response = client.get(reverse("report_suggest"), {"target": target, "title": "elevator"})
    assert response.status_code == 400


# --- reports filed before titles were public -------------------------------------------------


def _surfaces(client, building):
    """What each student-facing surface shows for ``building`` to whoever ``client`` is."""
    page = client.get(
        reverse("building_detail", args=[building.pk]), {"tab": "reports"}
    ).content.decode()
    campus = client.get(reverse("map"), {"q": building.name})
    row = next(b for b in campus.context["map_data"]["buildings"] if b["id"] == building.pk)
    found = {
        "card": "Elevator broken" in page,
        "header chip": "1 known issue</a>" in page,
        "map chip": row["known_issues"] == 1,
        "search chip": "1 known issue</span>" in campus.content.decode(),
    }
    if "_auth_user_id" in client.session:
        suggested = client.get(
            reverse("report_suggest"),
            {"target": f"building:{building.pk}", "title": "elevator"},
        ).json()["results"]
        found["suggestions"] = bool(suggested)
    assert "author-name" not in page and "author-name" not in campus.content.decode()
    return found


@pytest.fixture
def cutoff(settings):
    settings.REPORTS_PUBLIC_FROM = timezone.now() - timedelta(days=1)
    return settings.REPORTS_PUBLIC_FROM


def _filed(report, when):
    Report.objects.filter(pk=report.pk).update(created_at=when)
    return report


@pytest.mark.parametrize("signed_in", [True, False])
def test_an_old_report_is_hidden_from_other_students_everywhere(client, cutoff, signed_in):
    building = _building()
    old = _filed(
        _report(building, "Elevator broken", user=_user("author-name")),
        cutoff - timedelta(seconds=1),
    )
    if signed_in:
        client.force_login(_user())
    assert not any(_surfaces(client, building).values())
    if signed_in:
        assert _voice(client, old).status_code == 404
        assert old.voice_count() == 1
        assert _post(client, building).status_code == 302  # no duplicate card


@pytest.mark.parametrize("who", ["owner", "staff"])
def test_the_owner_and_staff_still_see_an_old_report(client, cutoff, who):
    building = _building()
    author = _user("author-name")
    _filed(_report(building, "Elevator broken", user=author), cutoff - timedelta(days=30))
    viewer = author
    if who == "staff":
        viewer = _user("staff-member")
        viewer.is_staff = True
        viewer.save()
    client.force_login(viewer)
    page = client.get(reverse("building_detail", args=[building.pk]), {"tab": "reports"})
    assert "Elevator broken" in page.content.decode()
    payload = client.get(reverse("map")).context["map_data"]
    assert payload["buildings"][0]["known_issues"] == 1
    # The owner already has a voice on it, so only staff are offered it as a duplicate.
    assert ("This looks already reported" in _post(client, building).content.decode()) == (
        who == "staff"
    )


def test_a_new_report_shows_everywhere(client, cutoff):
    building = _building()
    _filed(_report(building, "Elevator broken", user=_user("author-name")), cutoff)
    client.force_login(_user())
    assert all(_surfaces(client, building).values())
    content = _post(client, building).content.decode()
    assert "This looks already reported" in content and "author-name" not in content


def test_by_default_public_reports_start_when_the_feature_was_deployed(settings):
    settings.REPORTS_PUBLIC_FROM = None
    deployed = (
        MigrationRecorder(connection)
        .migration_qs.get(app="resources", name="0041_reports_public_from_marker")
        .applied
    )
    building = _building()
    before = _filed(_report(building, "Before"), deployed - timedelta(seconds=1))
    after = _filed(_report(building, "After"), deployed + timedelta(seconds=1))
    shown = Report.objects.shown_to(None)
    assert after in shown and before not in shown

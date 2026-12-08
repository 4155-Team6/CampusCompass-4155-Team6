"""Report titles, voices, status transitions, list helpers, admin and the 0039 backfill."""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone

from resources.models import Building, ParkingFacility, Report, ReportVoice
from resources.reports import change_status
from resources.test_migration_helpers import migrate_to, migrate_to_latest

pytestmark = pytest.mark.django_db

OPEN, IN_PROGRESS = Report.Status.OPEN, Report.Status.IN_PROGRESS
RESOLVED, DISMISSED = Report.Status.RESOLVED, Report.Status.DISMISSED
ALLOWED = {
    (OPEN, IN_PROGRESS),
    (OPEN, RESOLVED),
    (OPEN, DISMISSED),
    (IN_PROGRESS, OPEN),
    (IN_PROGRESS, RESOLVED),
    (IN_PROGRESS, DISMISSED),
    (RESOLVED, OPEN),
}
EVERY_PAIR = [(a, b) for a in Report.Status.values for b in Report.Status.values]


def _user(name="student", **extra):
    return get_user_model().objects.create_user(name, password="pw-for-tests-1", **extra)


def _building(name="Atkins"):
    return Building.objects.create(name=name, latitude=35.3, longitude=-80.7)


def _report(building=None, user=None, **fields):
    fields.setdefault("description", "The door is stuck.")
    return Report.objects.create(
        user=user,
        target_type=Report.TargetType.BUILDING,
        target_id=(building or _building()).pk,
        **fields,
    )


def _set(report, **fields):
    Report.objects.filter(pk=report.pk).update(**fields)
    report.refresh_from_db()
    return report


@pytest.mark.parametrize("current,new", EVERY_PAIR)
def test_staff_can_make_exactly_the_allowed_transitions(current, new):
    staff = _user("staff", is_staff=True)
    report = _set(_report(), status=current)
    if (current, new) in ALLOWED:
        now = timezone.now()
        change_status(report, new, actor=staff, now=now, note="Why.")
        report.refresh_from_db()
        assert report.status == new
        assert report.status_changed_at == now
        assert report.resolved_by == (staff if new == RESOLVED else None)
    else:
        with pytest.raises(ValidationError):
            change_status(report, new, actor=staff)
        report.refresh_from_db()
        assert (report.status, report.status_changed_at) == (current, None)


@pytest.mark.parametrize("current,new", sorted(ALLOWED - {(RESOLVED, OPEN)}))
def test_a_student_can_only_reopen(current, new):
    report = _set(_report(), status=current)
    with pytest.raises(ValidationError, match="Only staff"):
        change_status(report, new, actor=_user())


def test_fixing_and_reopening_keeps_the_tracking_fields():
    staff = _user("staff", is_staff=True)
    report = _report()
    for times in (1, 2):
        change_status(report, RESOLVED, actor=staff, note="Door replaced.")
        assert report.fixed_at == report.status_changed_at
        assert report.status_note == "Door replaced."
        change_status(report, OPEN, actor=staff)
        report.refresh_from_db()
        assert (report.fixed_at, report.resolved_by, report.status_note) == (None, None, "")
        assert report.reopened_count == times


def test_going_back_from_in_progress_is_not_a_reopen():
    staff = _user("staff", is_staff=True)
    report = _report()
    change_status(report, IN_PROGRESS, actor=staff)
    change_status(report, OPEN, actor=staff)
    assert report.reopened_count == 0


@pytest.mark.parametrize(
    "age,allowed",
    [
        (timedelta(days=7) - timedelta(seconds=1), True),
        (timedelta(days=7), True),
        (timedelta(days=7, seconds=1), False),
    ],
)
def test_the_student_reopen_window(age, allowed):
    now = timezone.now()
    report = _set(_report(), status=RESOLVED, fixed_at=now - age)
    student = _user()
    if allowed:
        change_status(report, OPEN, actor=student, now=now)
        assert (report.status, report.reopened_count) == (OPEN, 1)
    else:
        with pytest.raises(ValidationError, match="more than 7 days ago"):
            change_status(report, OPEN, actor=student, now=now)


def test_the_reopen_window_follows_the_setting_and_does_not_bind_staff(settings):
    settings.REPORT_REOPEN_DAYS = 1
    report = _set(_report(), status=RESOLVED, fixed_at=timezone.now() - timedelta(days=2))
    with pytest.raises(ValidationError):
        change_status(report, OPEN, actor=_user())
    change_status(report, OPEN, actor=_user("staff", is_staff=True))
    assert report.status == OPEN


def test_a_fix_with_no_recorded_time_is_reopened_by_staff_only():
    report = _set(_report(), status=RESOLVED)
    with pytest.raises(ValidationError):
        change_status(report, OPEN, actor=_user())


def test_an_out_of_date_copy_cannot_reopen_or_overwrite_a_dismissal():
    staff = _user("staff", is_staff=True)
    stale = _report()
    _set(Report.objects.get(pk=stale.pk), status=DISMISSED)
    with pytest.raises(ValidationError):
        change_status(stale, RESOLVED, actor=staff)


def test_a_status_note_over_200_characters_is_refused():
    with pytest.raises(ValidationError, match="200"):
        change_status(_report(), RESOLVED, actor=_user(is_staff=True), note="x" * 201)


def test_student_status_labels():
    labels = [Report(status=status).student_status for status in (OPEN, IN_PROGRESS)]
    labels += [Report(status=status).student_status for status in (RESOLVED, DISMISSED)]
    assert labels == ["Reported", "In progress", "Fixed", "Closed"]


def test_a_new_report_gets_a_title_and_its_authors_voice():
    author = _user()
    report = _report(user=author)
    assert report.title == "Problem: Atkins"
    assert report.voice_count() == 1
    assert report.voices.get().user == author
    report.save()
    assert report.voice_count() == 1


def test_titles_use_the_issue_type_keep_a_given_one_and_stay_within_80():
    building = _building("B" * 100)
    typed = _report(building, issue_type=Report.IssueType.SAFETY_OR_ACCESS)
    assert typed.title.startswith("Safety or access: BBB") and len(typed.title) == 80
    assert _report(building, title="Lift is out").title == "Lift is out"


def test_the_database_refuses_a_blank_title():
    report = _report()
    with pytest.raises(IntegrityError), transaction.atomic():
        Report.objects.filter(pk=report.pk).update(title="")


def test_a_student_has_one_voice_per_report():
    author = _user()
    report = _report(user=author)
    with pytest.raises(IntegrityError), transaction.atomic():
        ReportVoice.objects.create(report=report, user=author)
    ReportVoice.objects.create(report=report, user=_user("other"))
    assert report.voice_count() == 2


def test_visible_reports_and_possible_duplicates():
    building, elsewhere, now = _building(), _building("Cone"), timezone.now()
    broken = Report.IssueType.CLOSED_OR_BROKEN

    def make(status=OPEN, place=building, issue_type=broken, fixed_days=None):
        report = _report(place, issue_type=issue_type)
        fixed_at = None if fixed_days is None else now - timedelta(days=fixed_days)
        return _set(report, status=status, fixed_at=fixed_at)

    reported, working = make(), make(IN_PROGRESS)
    just_fixed = make(RESOLVED, fixed_days=3)
    make(RESOLVED, fixed_days=3.01)
    make(RESOLVED)  # fixed before the time was recorded
    make(DISMISSED)
    make(place=elsewhere)
    other_type = make(issue_type=Report.IssueType.WRONG_INFORMATION)
    parking = ParkingFacility.objects.create(
        name="Deck", latitude=35.3, longitude=-80.7, total_spaces=10, occupied_spaces=0
    )
    assert parking.pk  # same id space as buildings: the target type must separate them
    Report.objects.create(target_type="parking", target_id=building.pk, issue_type=broken)

    visible = Report.objects.visible_for("building", building.pk, now=now)
    assert set(visible) == {reported, working, just_fixed, other_type}
    duplicates = Report.objects.possible_duplicates("building", building.pk, broken, now=now)
    assert set(duplicates) == {reported, working, just_fixed}
    assert not Report.objects.possible_duplicates("building", building.pk, "", now=now)
    with pytest.raises(ValueError):
        Report.objects.visible_for("announcement", 1)


def test_the_form_gives_its_author_a_voice(client):
    author, building = _user(), _building()
    client.force_login(author)
    response = client.post(
        reverse("report_new"),
        {
            "target": f"building:{building.pk}",
            "issue_type": "closed_or_broken",
            "title": "Door stuck",
        },
    )
    assert response.status_code == 302
    report = Report.objects.get()
    assert (report.title, report.issue_type) == ("Door stuck", "closed_or_broken")
    assert [voice.user for voice in report.voices.all()] == [author]


def _admin_data(report, **changes):
    data = {
        "user": report.user_id or "",
        "target_type": report.target_type,
        "target_id": report.target_id,
        "title": report.title,
        "issue_type": report.issue_type,
        "description": report.description,
        "status": report.status,
        "status_note": report.status_note,
        "previous_report": "",
        "voices-TOTAL_FORMS": "0",
        "voices-INITIAL_FORMS": "0",
    }
    return {**data, **changes}


def test_admin_shows_title_place_and_voices(admin_client):
    report = _report(user=_user(), title="Lift is out")
    listing = admin_client.get(reverse("admin:resources_report_changelist")).content.decode()
    assert "Lift is out" in listing and "Atkins" in listing
    assert 'class="field-voice_total">1<' in listing
    page = admin_client.get(reverse("admin:resources_report_change", args=[report.pk]))
    assert 'name="voices-0-user"' not in page.content.decode()
    assert "student" in page.content.decode()


def test_an_admin_status_edit_follows_the_rules(admin_client):
    report = _set(_report(), status_note="Waiting on a part.")
    url = reverse("admin:resources_report_change", args=[report.pk])
    assert admin_client.post(url, _admin_data(report, _transition=RESOLVED)).status_code == 302
    report.refresh_from_db()
    assert report.status == RESOLVED and report.fixed_at and report.resolved_by
    assert report.status_note == ""

    refused = admin_client.post(url, _admin_data(report, _transition=DISMISSED))
    assert refused.status_code == 200
    assert "cannot be changed to dismissed" in refused.content.decode()
    report.refresh_from_db()
    assert report.status == RESOLVED


@pytest.mark.django_db(transaction=True)
def test_the_backfill_titles_and_voices_existing_reports_and_reverses():
    before = ("resources", "0038_report_status_fields_and_voices")
    after = ("resources", "0039_backfill_report_titles_and_voices")
    try:
        apps = migrate_to(before)
        OldReport = apps.get_model("resources", "Report")
        author = apps.get_model("auth", "User").objects.create(username="author")
        building = apps.get_model("resources", "Building").objects.create(
            name="Atkins", latitude=35.3, longitude=-80.7
        )

        def old(description, user=author, target_id=building.pk):
            return OldReport.objects.create(
                user=user, target_type="building", target_id=target_id, description=description
            ).pk

        long = old("Door\nstuck " + "x" * 100)
        empty = old("   ")
        orphan = old("", user=None, target_id=999999)

        apps = migrate_to(after)
        NewReport = apps.get_model("resources", "Report")
        Voice = apps.get_model("resources", "ReportVoice")
        titles = dict(NewReport.objects.values_list("pk", "title"))
        assert titles[long] == ("Door stuck " + "x" * 100)[:80]
        assert titles[empty] == "Problem: Atkins"
        assert titles[orphan] == "Problem: a removed place"
        assert sorted(Voice.objects.values_list("report_id", flat=True)) == [long, empty]
        voice = Voice.objects.get(report_id=long)
        assert voice.created_at == NewReport.objects.get(pk=long).created_at

        apps = migrate_to(before)
        assert not apps.get_model("resources", "ReportVoice").objects.exists()
        assert set(apps.get_model("resources", "Report").objects.values_list("title")) == {("",)}
        migrate_to(after)
    finally:
        migrate_to_latest()

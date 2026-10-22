"""Phase 13: the loader records where each off-page building's hours come from and keeps the
facility's own hours as text, never as door access."""

import json
import re
from datetime import date, time
from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import CommandError, call_command
from django.urls import reverse

from resources.access import access_now
from resources.access_loader import load_access_schedule
from resources.access_schedule_data import (
    ACCESS_SCHEDULES,
    FACILITY_HOURS,
    SEEDED_NOT_ON_ACCESS_PAGE,
    SOURCE_RETRIEVED,
    SOURCE_URL,
    win,
)
from resources.models import Building, BuildingAccessWindow, Resource

pytestmark = pytest.mark.django_db

RETRIEVED = date.fromisoformat(SOURCE_RETRIEVED)
NOTE = "Mon-Thu 7 AM-2 AM; Fri 7 AM-9 PM"


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def make_building(name="Test Hall", **extra):
    return Building.objects.create(
        name=name,
        campus_number=extra.pop("campus_number", name[:4]),
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
        building_type="academic",
        **extra,
    )


def load(facility_hours, stdout=None):
    return load_access_schedule(
        schedules=[],
        periods=[],
        source_url=SOURCE_URL,
        retrieved_on=RETRIEVED,
        facility_hours=facility_hours,
        stdout=stdout,
    )


def entry(**overrides):
    row = {
        "seed_name": "Test Hall",
        "status": "own_page",
        "note": NOTE,
        "source_url": "https://example.edu/hours",
    }
    row.update(overrides)
    return [row]


# --- the data ---------------------------------------------------------------------------


def test_every_building_not_on_the_access_page_has_exactly_one_entry():
    names = [row["seed_name"] for row in FACILITY_HOURS]
    assert sorted(names) == sorted(SEEDED_NOT_ON_ACCESS_PAGE)
    assert len(names) == len(set(names))
    on_page = {row["seed_name"] for row in ACCESS_SCHEDULES}
    assert not on_page & set(names)


def test_the_entries_have_the_statuses_the_team_chose():
    by_name = {row["seed_name"]: row for row in FACILITY_HOURS}
    own_page = {n for n, r in by_name.items() if r["status"] == "own_page"}
    assert own_page == {
        "University Recreation Center",
        "Belk Gymnasium",
        "Barnhardt Student Activity Center",
        "Cone University Center",
        "Atkins",
        "Popp Martin Student Union",
        "Jamil Niner Student Pantry",
        "Cato Hall",
        "Johnson Band Center",
    }
    for name in own_page:
        assert by_name[name]["note"]
        assert "door_access" not in by_name[name]
    assert not any("door_access" in r for r in FACILITY_HOURS)
    plain = [r for r in FACILITY_HOURS if r["status"] == "not_published"]
    assert {r["seed_name"] for r in plain} == {
        "Robinson Hall",
        "Kennedy",
        "Hickory",
        "Cedar",
        "Charlotte Engineering Early College",
        "Charlotte Teacher Early College",
        "Kulwicki Motorsports Laboratory",
        "Prospector",
        "South Village Crossing",
    }
    assert all("note" not in r for r in plain)


def test_atkins_note_keeps_the_2_am_close_as_text():
    atkins = next(r for r in FACILITY_HOURS if r["seed_name"] == "Atkins")
    assert atkins["note"].startswith("Mon-Thu 7 AM-2 AM")
    assert atkins["source_url"] == "https://library.charlotte.edu/visit-study/hours"


def test_every_unverified_entry_says_why():
    verify = {r["seed_name"] for r in FACILITY_HOURS if r.get("verify")}
    assert {"Belk Gymnasium", "Johnson Band Center"} <= verify


# --- loading ------------------------------------------------------------------------------


def test_own_page_sets_status_note_and_source():
    building = make_building()
    summary = load(entry())
    building.refresh_from_db()
    assert building.access_schedule_status == "own_page"
    assert building.facility_hours_note == NOTE
    assert building.access_source_url == "https://example.edu/hours"
    assert building.access_retrieved_on is None  # no retrieval date was given, none is invented
    assert not building.access_windows.exists()  # text only, never windows
    assert "1 buildings updated (1 statuses, 1 notes)" in summary


def test_not_published_sets_the_status_and_leaves_the_note_empty():
    building = make_building()
    load(entry(status="not_published", note=None, source_url=""))
    building.refresh_from_db()
    assert building.access_schedule_status == "not_published"
    assert building.facility_hours_note is None and building.access_source_url == ""


def test_an_entry_asking_for_door_access_windows_is_refused_and_creates_none():
    building = make_building()
    windows = [win([0, 1, 2, 3, 4], "07:00", "19:30", "open")]
    out = StringIO()
    summary = load(entry(status="not_published", note=None, door_access={"term": windows}), out)
    assert "door_access is not allowed" in out.getvalue() and "invalid rows skipped" in summary
    building.refresh_from_db()
    assert not building.access_windows.exists()
    assert building.access_schedule_status == "unknown"


def test_robinson_hall_and_kennedy_are_not_published_with_no_note_and_no_windows():
    for name in ("Robinson Hall", "Kennedy"):
        row = next(r for r in FACILITY_HOURS if r["seed_name"] == name)
        assert row == {"seed_name": name, "status": "not_published"}


def test_a_second_run_changes_nothing():
    make_building()
    load(entry())
    before = list(Building.objects.values())
    summary = load(entry())
    assert list(Building.objects.values()) == before
    assert "0 buildings updated" in summary


def test_an_admin_set_status_note_and_source_survive():
    building = make_building(
        access_schedule_status="published",
        access_source_url="https://admin.example/own",
        facility_hours_note="Admin: ask the front desk",
    )
    load(entry())
    building.refresh_from_db()
    assert building.access_schedule_status == "published"
    assert building.access_source_url == "https://admin.example/own"
    assert building.facility_hours_note == "Admin: ask the front desk"


def test_status_and_note_are_filled_independently():
    only_note = make_building("Has Status", access_schedule_status="not_published")
    only_status = make_building("Has Note", facility_hours_note="Admin text")
    load(entry(seed_name="Has Status") + entry(seed_name="Has Note"))
    only_note.refresh_from_db()
    only_status.refresh_from_db()
    assert only_note.access_schedule_status == "not_published"  # admin's status kept
    assert only_note.facility_hours_note == NOTE  # empty note filled
    assert only_status.access_schedule_status == "own_page"  # unknown status filled
    assert only_status.facility_hours_note == "Admin text"  # admin's note kept


def test_a_cleared_note_is_filled_again_only_while_it_is_empty():
    building = make_building()
    load(entry())
    Building.objects.filter(pk=building.pk).update(facility_hours_note="")
    load(entry())
    building.refresh_from_db()
    assert building.facility_hours_note == NOTE


def test_an_unmatched_name_is_reported_and_nothing_is_created():
    make_building("Other Hall")
    out = StringIO()
    buildings, resources = Building.objects.count(), Resource.objects.count()
    summary = load(entry(seed_name="Nowhere Hall"), stdout=out)
    assert "facility hours unmatched, not created: Nowhere Hall" in out.getvalue()
    assert "1 unmatched (Nowhere Hall)" in summary
    assert (Building.objects.count(), Resource.objects.count()) == (buildings, resources)


@pytest.mark.parametrize(
    "bad,reason",
    [
        ({"status": "published"}, "status"),
        ({"status": "unknown"}, "status"),
        ({"note": "x" * 501}, "longer than 500"),
        ({"source_url": "ftp://example.edu"}, "web address"),
        ({"note": None}, "own_page needs the hours text"),
        (
            {"door_access": {"term": [win([0], "07:00", "19:00", "open")]}},
            "door_access is not allowed",
        ),
    ],
)
def test_an_invalid_entry_is_skipped_and_reported(bad, reason):
    building = make_building()
    out = StringIO()
    summary = load(entry(**bad), stdout=out)
    assert reason in out.getvalue() and "invalid rows skipped" in summary
    building.refresh_from_db()
    assert building.access_schedule_status == "unknown" and not building.access_windows.exists()


def test_a_bad_entry_does_not_stop_the_good_ones():
    make_building("Bad Hall")
    good = make_building("Good Hall")
    load(entry(seed_name="Bad Hall", status="nope") + entry(seed_name="Good Hall"))
    good.refresh_from_db()
    assert good.facility_hours_note == NOTE


def test_no_door_access_window_is_made_from_a_note_so_a_2_am_close_stays_text():
    make_building()
    load(entry(note="Mon-Thu 7 AM-2 AM"))
    assert BuildingAccessWindow.objects.count() == 0


# --- the seed, on real data -------------------------------------------------------------------


def test_the_seed_records_every_off_page_building_and_is_idempotent():
    out = StringIO()
    call_command("seed_demo", "--full", verbosity=0, stdout=out)
    text = out.getvalue()
    assert "facility hours: 18 buildings updated" in text
    assert "to verify before the demo: Belk Gymnasium" in text
    for name in SEEDED_NOT_ON_ACCESS_PAGE:
        status = Building.objects.get(name=name).access_schedule_status
        assert status in ("own_page", "not_published"), name
    atkins = Building.objects.get(name="Atkins")
    assert atkins.facility_hours_note.startswith("Mon-Thu 7 AM-2 AM")
    assert atkins.access_source_url == "https://library.charlotte.edu/visit-study/hours"
    assert not atkins.access_windows.exists()
    for name in ("Robinson Hall", "Kennedy"):
        building = Building.objects.get(name=name)
        assert building.access_schedule_status == "not_published"
        assert not building.access_windows.exists() and not building.facility_hours_note
    before = list(Building.objects.order_by("pk").values())
    windows = BuildingAccessWindow.objects.count()
    second = StringIO()
    call_command("seed_demo", "--full", verbosity=0, stdout=second)
    assert list(Building.objects.order_by("pk").values()) == before
    assert BuildingAccessWindow.objects.count() == windows
    assert "facility hours: 0 buildings updated" in second.getvalue()


def test_status_and_note_never_change_what_access_now_answers():
    """access.py is untouched: own_page, not_published and a note are labels and text, so a
    building answers exactly as it did while it was unknown."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    moment = datetime(2026, 10, 20, 12, tzinfo=ZoneInfo("America/New_York"))
    for typical in ({}, {"typical_open_time": time(7), "typical_close_time": time(22)}):
        plain = make_building("Plain Hall", **typical)
        labelled = make_building(
            "Labelled Hall",
            access_schedule_status="own_page",
            access_source_url="https://example.edu/hours",
            facility_hours_note="Mon-Thu 7 AM-2 AM",
            **typical,
        )
        assert access_now(plain, moment) == access_now(labelled, moment)
        plain.delete()
        labelled.delete()


# --- the note is private and the door-access rules are unchanged ----------------------------------


def test_a_note_with_no_windows_adds_no_structured_times_anywhere_and_is_in_no_public_json(client):
    building = make_building(
        access_schedule_status="own_page",
        facility_hours_note="Mon-Thu 7 AM-2 AM; Fri 7 AM-9 PM; secret-note-marker",
        access_source_url="https://example.edu/hours",
    )
    resource = Resource.objects.create(
        name="Lobby seating",
        building=building,
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
    )
    # the door-access answer: unknown, with no times at all
    status = access_now(building)
    assert status.level is None and status.today_windows == [] and status.next_change_at is None

    map_page = client.get(reverse("map")).content.decode()
    payload = json.loads(
        re.search(
            r'<script id="cc-map-data" type="application/json">(.*?)</script>', map_page, re.S
        ).group(1)
    )
    entry_ = payload["buildings"][0]
    assert "facility_hours_note" not in entry_
    assert entry_["access"]["level"] is None
    assert entry_["access"]["today_windows"] == [] and entry_["access"]["next_change_at"] is None
    assert "facility_hours_note" not in payload["resources"][0]

    near_me = client.get(reverse("near_me"), {"lat": "35.3", "lng": "-80.7"})
    assert near_me.status_code == 200
    pages = {
        "map": map_page,
        "near_me": near_me.content.decode(),
        "building": client.get(reverse("building_detail", args=[building.pk])).content.decode(),
        "resource": client.get(reverse("resource_detail", args=[resource.pk])).content.decode(),
    }
    for label, content in pages.items():
        assert "secret-note-marker" not in content, label
        assert "facility_hours_note" not in content, label


def test_the_pantry_note_follows_its_own_page_not_the_reversed_wording():
    pantry = next(r for r in FACILITY_HOURS if r["seed_name"] == "Jamil Niner Student Pantry")
    assert "by appointment, 4-4:45 PM walk-ins" in pantry["note"]
    assert "appointments after 4 PM" not in pantry["note"]
    assert pantry["verify"]  # the deviation from the task text is recorded


# --- check_seed_drift ------------------------------------------------------------------------


def test_check_seed_drift_covers_the_access_sources_and_notes():
    call_command("seed_demo", "--full", verbosity=0, stdout=StringIO())
    clean = StringIO()
    call_command("check_seed_drift", stdout=clean)
    assert "Checking access sources..." in clean.getvalue()
    assert "No drift found." in clean.getvalue()

    Building.objects.filter(name="Atkins").update(facility_hours_note="Admin changed this")
    Building.objects.filter(name="Barnard").update(access_schedule_status="own_page")
    drifted = StringIO()
    with pytest.raises(CommandError):  # drift exits non-zero (Phase 18 task 11)
        call_command("check_seed_drift", stdout=drifted)
    text = drifted.getvalue()
    assert "Building 'Atkins' — facility_hours_note" in text
    assert "Building 'Barnard' — access_schedule_status" in text
    assert "No drift found." not in text

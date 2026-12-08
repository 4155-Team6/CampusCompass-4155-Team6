"""Group A, Phases 11-12 (docs/pipeline/group-a/09-phase11-13-group-a-plan.md):
directions helper (Phase 1 of the plan), later extended with past events,
.ics export, Updates versus tips, and contacts.

In its own file for the same end-of-file-conflict reason as the other
test_phase*_group_a.py files.
"""

from datetime import date
from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.exceptions import ValidationError
from django.test import Client
from django.urls import reverse

from resources.contacts import contact_for_target, report_mailto
from resources.directions import directions_url
from resources.models import Building, Category, ParkingFacility, Report, Resource
from resources.views import map_payload

# --- T1 directions_url -------------------------------------------------------


def test_directions_url_exact_urls():
    urls = directions_url(35.307100, -80.735200)
    assert urls.google == (
        "https://www.google.com/maps/dir/?api=1&destination=35.307100,-80.735200"
        "&travelmode=walking"
    )
    assert urls.apple == "https://maps.apple.com/?daddr=35.307100,-80.735200&dirflg=w"


def test_directions_url_accepts_decimal_float_and_str_equally():
    expected = directions_url(Decimal("35.3071"), -80.7352)
    assert directions_url(35.3071, -80.7352) == expected
    assert directions_url("35.3071", "-80.7352") == expected


def test_directions_url_never_uses_scientific_notation():
    urls = directions_url(1e-05, -0.00001)
    assert "destination=0.000010,-0.000010&" in urls.google
    assert "daddr=0.000010,-0.000010&" in urls.apple
    for lat, lng in [(1e-7, 1e-7), (Decimal("1E-8"), 0), (0, 0), (-0.0000001, 0)]:
        urls = directions_url(lat, lng)
        google_coordinates = urls.google.split("destination=")[1].split("&")[0]
        apple_coordinates = urls.apple.split("daddr=")[1].split("&")[0]
        assert "e" not in google_coordinates.lower()
        assert "e" not in apple_coordinates.lower()
        assert google_coordinates == apple_coordinates


@pytest.mark.parametrize(
    "lat, lng",
    [
        (91, 0),
        (-90.000001, 0),
        (0, 180.5),
        (float("nan"), 0),
        (0, float("inf")),
        (None, 0),
        (0, None),
        (True, 0),
        ("abc", 0),
    ],
)
def test_directions_url_rejects_bad_coordinates(lat, lng):
    with pytest.raises(ValueError):
        directions_url(lat, lng)


def test_directions_url_accepts_boundaries():
    assert directions_url(90, 180).google.endswith(
        "destination=90.000000,180.000000&travelmode=walking"
    )
    assert "destination=-90.000000,-180.000000" in directions_url(-90, -180).google


def test_directions_url_carries_no_key_or_user_identifier():
    for url in directions_url(35.3, -80.7):
        lowered = url.lower()
        assert "key=" not in lowered and "apikey" not in lowered and "user" not in lowered


# --- T2 payload keys -----------------------------------------------------------


@pytest.fixture
def campus(db):
    building = Building.objects.create(
        name="Atkins",
        campus_number="0004",
        latitude=Decimal("35.305808"),
        longitude=Decimal("-80.732184"),
        building_type="academic",
    )
    category = Category.objects.create(name="Study", icon_key="study", rank_tier=3)
    resource = Resource.objects.create(
        name="Quiet Floor",
        building=building,
        latitude=Decimal("35.305900"),
        longitude=Decimal("-80.732100"),
    )
    resource.categories.add(category)
    parking = ParkingFacility.objects.create(
        name="Lot 5",
        facility_type="lot",
        permit_type="student",
        total_spaces=100,
        occupied_spaces=10,
        latitude=Decimal("35.310000"),
        longitude=Decimal("-80.730000"),
    )
    return building, resource, parking


def test_map_payload_entries_carry_directions_with_their_own_coordinates(campus):
    payload = map_payload()
    for key in ("buildings", "resources", "parking"):
        assert payload[key], key
        for entry in payload[key]:
            assert set(entry["directions"]) == {"google", "apple"}
            assert (
                f"destination={entry['lat']:.6f},{entry['lng']:.6f}"
                in entry["directions"]["google"]
            )
            assert f"daddr={entry['lat']:.6f},{entry['lng']:.6f}" in entry["directions"]["apple"]


def test_near_me_results_carry_directions_and_keep_existing_keys(campus):
    _building, resource, _parking = campus
    response = Client().get(reverse("near_me"), {"lat": "35.3058", "lng": "-80.7321"})
    assert response.status_code == 200
    row = response.json()["results"][0]
    assert {"score", "tier", "is_closed", "distance_miles", "walk_minutes", "availability"} <= set(
        row
    )
    assert f"destination={float(resource.latitude):.6f},{float(resource.longitude):.6f}" in (
        row["directions"]["google"]
    )


# --- T10 contact fields ----------------------------------------------------------


def test_building_and_parking_contacts_default_blank_and_validate_email(campus):
    building, _resource, parking = campus
    for obj in (building, parking):
        obj.refresh_from_db()
        assert (obj.contact_name, obj.contact_email, obj.contact_phone) == ("", "", "")
        obj.contact_email = "not-an-email"
        with pytest.raises(ValidationError) as error:
            obj.full_clean()
        assert "contact_email" in error.value.message_dict


# --- T11 contact_for_target and report_mailto ------------------------------------


def _set_contact(building, email="atkins@uncc.example"):
    building.contact_name = "Atkins Front Desk"
    building.contact_email = email
    building.contact_phone = "704-555-0100"
    building.save()


def test_resource_in_a_building_uses_the_buildings_contact(campus):
    building, resource, _parking = campus
    _set_contact(building)
    contact = contact_for_target("resource", resource.pk)
    assert contact.source == "resource_building"
    assert (contact.name, contact.email, contact.phone) == (
        "Atkins Front Desk",
        "atkins@uncc.example",
        "704-555-0100",
    )
    assert contact.target_label == resource.name


def test_standalone_resource_has_no_contact_and_no_mailto(campus):
    standalone = Resource.objects.create(
        name="Bench", latitude=Decimal("35.3"), longitude=Decimal("-80.7")
    )
    contact = contact_for_target("resource", standalone.pk)
    assert contact.source == "none"
    assert report_mailto(contact, "It is broken", reported_on=date(2026, 10, 20)) == ""


def test_contact_for_deleted_or_unknown_target_is_none(campus):
    building, _resource, parking = campus
    building_pk, parking_pk = building.pk, parking.pk
    building.delete()
    parking.delete()
    assert contact_for_target("building", building_pk) is None
    assert contact_for_target("parking", parking_pk) is None
    assert contact_for_target("resource", 999999) is None
    assert contact_for_target("bogus", 1) is None


def test_building_and_parking_contacts_resolve(campus):
    building, _resource, parking = campus
    _set_contact(building)
    assert contact_for_target("building", building.pk).source == "building"
    assert contact_for_target("parking", parking.pk).source == "parking"


def test_mailto_encodes_hostile_description_and_keeps_two_parameters(campus):
    building, _resource, _parking = campus
    _set_contact(building)
    contact = contact_for_target("building", building.pk)
    description = 'Door "stuck" & loud\n?x=1'
    link = report_mailto(contact, description, reported_on=date(2026, 10, 20))
    assert link.startswith("mailto:atkins@uncc.example?")
    for encoded in ("%26", "%22", "%0A", "%3F"):
        assert encoded in link
    query = parse_qs(urlsplit(link).query)
    assert set(query) == {"subject", "body"}
    assert query["subject"] == ["Campus Compass report: Atkins"]
    assert query["body"][0].startswith(description)
    assert query["body"][0].endswith("Reported through Campus Compass on 2026-10-20.")


def test_mailto_for_a_5000_character_description_stays_under_2000(campus):
    building, _resource, _parking = campus
    _set_contact(building)
    contact = contact_for_target("building", building.pk)
    link = report_mailto(contact, "a" * 5000, reported_on=date(2026, 10, 20))
    assert len(link) < 2000


def test_mailto_never_contains_the_reporters_identity(campus):
    building, _resource, _parking = campus
    _set_contact(building)
    reporter = get_user_model().objects.create_user(
        username="secret-reporter", email="reporter@example.edu"
    )
    report = Report.objects.create(
        user=reporter, target_type="building", target_id=building.pk, description="Broken door"
    )
    contact = contact_for_target("building", building.pk)
    link = report_mailto(contact, report.description, reported_on=date(2026, 10, 20))
    assert "secret-reporter" not in link and "reporter%40example" not in link


# --- T11 admin report queue ------------------------------------------------------


def _staff_client():
    staff = get_user_model().objects.create_superuser(username="admin", password="pw-not-secret")
    client = Client()
    client.force_login(staff)
    return client


def _many_reports(campus, count=25):
    building, resource, parking = campus
    targets = [("building", building.pk), ("resource", resource.pk), ("parking", parking.pk)]
    for index in range(count):
        target_type, target_id = targets[index % 3]
        Report.objects.create(
            user=None, target_type=target_type, target_id=target_id, description=f"Issue {index}"
        )


def test_admin_report_list_shows_contacts_with_constant_queries(
    campus, django_assert_max_num_queries
):
    building, _resource, parking = campus
    _set_contact(building)
    parking.contact_email = "parking@uncc.example"
    parking.save()
    client = _staff_client()
    _many_reports(campus, count=6)
    with django_assert_max_num_queries(25) as small:
        client.get(reverse("admin:resources_report_changelist"))
    small_count = len(small.captured_queries)
    _many_reports(campus, count=24)
    with django_assert_max_num_queries(small_count) as big:
        response = client.get(reverse("admin:resources_report_changelist"))
    assert response.status_code == 200
    assert len(big.captured_queries) <= small_count
    html = response.content.decode()
    assert "mailto:atkins@uncc.example" in html
    assert "mailto:parking@uncc.example" in html


def test_admin_report_on_blank_contact_says_no_contact_and_has_no_link(campus):
    building, _resource, _parking = campus
    Report.objects.create(
        user=None, target_type="building", target_id=building.pk, description="Broken door"
    )
    response = _staff_client().get(reverse("admin:resources_report_changelist"))
    assert response.status_code == 200
    assert "No contact on file" in response.content.decode()
    assert "mailto:" not in response.content.decode()


def test_admin_report_on_deleted_target_renders_200(campus):
    building, _resource, _parking = campus
    report = Report.objects.create(
        user=None, target_type="building", target_id=building.pk, description="Broken door"
    )
    building.delete()
    client = _staff_client()
    response = client.get(reverse("admin:resources_report_changelist"))
    assert response.status_code == 200
    assert "Target no longer exists" in response.content.decode()
    change = client.get(reverse("admin:resources_report_change", args=[report.pk]))
    assert change.status_code == 200
    assert "Target no longer exists" in change.content.decode()


def test_admin_report_change_form_shows_contact_and_link(campus):
    building, _resource, _parking = campus
    _set_contact(building)
    report = Report.objects.create(
        user=None, target_type="building", target_id=building.pk, description="Broken door"
    )
    response = _staff_client().get(reverse("admin:resources_report_change", args=[report.pk]))
    html = response.content.decode()
    assert "Atkins Front Desk" in html and "mailto:atkins@uncc.example" in html


def test_submitting_and_resolving_a_report_sends_no_email(campus):
    building, _resource, _parking = campus
    _set_contact(building)
    student = get_user_model().objects.create_user(username="student-a")
    client = Client()
    client.force_login(student)
    response = client.post(
        reverse("report_new"),
        {
            "target": f"building:{building.pk}",
            "issue_type": "closed_or_broken",
            "title": "Door stuck",
            "description": "The door will not open.",
        },
    )
    assert response.status_code == 302
    report = Report.objects.get()
    report.status = Report.Status.RESOLVED
    report.save()
    assert mail.outbox == []


def test_contact_fields_never_appear_in_student_facing_json(campus):
    building, _resource, parking = campus
    _set_contact(building)
    parking.contact_email = "parking@uncc.example"
    parking.save()
    payload = map_payload()
    for key in ("buildings", "resources", "parking", "events"):
        for entry in payload[key]:
            assert not [name for name in entry if name.startswith("contact_")]
    near = Client().get(reverse("near_me"), {"lat": "35.3058", "lng": "-80.7321"}).json()
    for row in near["results"]:
        assert not [name for name in row if name.startswith("contact_")]
    assert "atkins@uncc.example" not in str(payload) + str(near)


# --- Tester round 1: BUG-2 (email structure) and BUG-3 (link length) ---------------


@pytest.mark.parametrize(
    "email",
    ["x?bcc=evil@y.com", "a b@y.com", "a&b@y.com", "a#b@y.com", "a%40b@y.com", "a@b@y.com"],
)
def test_contact_email_that_could_alter_the_mailto_is_rejected(campus, email):
    building, _resource, parking = campus
    for obj in (building, parking):
        obj.contact_email = email
        with pytest.raises(ValidationError) as error:
            obj.full_clean()
        assert "contact_email" in error.value.message_dict


def test_report_mailto_refuses_an_unsafe_stored_address(campus):
    building, _resource, _parking = campus
    # Written past clean() (queryset update), as a script or old row could.
    Building.objects.filter(pk=building.pk).update(contact_email="x?bcc=evil@y.com")
    contact = contact_for_target("building", building.pk)
    assert contact.email == "x?bcc=evil@y.com"
    assert report_mailto(contact, "Broken door", reported_on=date(2026, 10, 20)) == ""


@pytest.mark.parametrize("description", ["\U0001f600" * 1500, "\n" * 1500, "中" * 1500])
def test_mailto_stays_within_2000_characters_for_heavy_encoding(campus, description):
    building, _resource, _parking = campus
    _set_contact(building)
    contact = contact_for_target("building", building.pk)
    link = report_mailto(contact, description, reported_on=date(2026, 10, 20))
    assert len(link) <= 2000
    query = parse_qs(urlsplit(link).query)
    assert set(query) == {"subject", "body"}
    assert "…" in query["body"][0]  # visible truncation marker
    assert query["body"][0].endswith("Reported through Campus Compass on 2026-10-20.")


def test_mailto_with_a_very_long_label_is_still_within_the_limit(campus):
    building, _resource, _parking = campus
    _set_contact(building)
    building.name = "N" * 190
    contact = contact_for_target("building", building.pk)._replace(target_label="\U0001f600" * 190)
    link = report_mailto(contact, "short", reported_on=date(2026, 10, 20))
    assert len(link) <= 2000

"""Phase 19f B: the Report page, a search-first place picker then the details form."""

import re
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from resources import report_picker
from resources.models import Building, ParkingFacility, Report, Resource

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def make_user(name="reporter"):
    return get_user_model().objects.create_user(username=name, password="pw")


def make_building(name="Woodward Hall", number="0025"):
    return Building.objects.create(
        name=name,
        campus_number=number,
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
        building_type="academic",
    )


def make_resource(name="2nd floor lounge", building=None, floor="2"):
    return Resource.objects.create(
        name=name,
        building=building,
        floor=floor,
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
    )


def make_lot(name="Woodward Lot"):
    return ParkingFacility.objects.create(
        name=name,
        facility_type="lot",
        permit_type="student",
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
    )


def get(client, **params):
    return client.get(reverse("report_new"), params).content.decode()


@pytest.fixture
def signed_in(client):
    user = make_user()
    client.force_login(user)
    return user


# --- step 1: search without JavaScript ----------------------------------------------------


def test_the_search_is_a_get_form_to_the_same_page_with_a_labelled_input(client, signed_in):
    content = get(client)
    form = content[content.index('<form method="get"') :][:900]
    assert f'action="{reverse("report_new")}"' in form
    assert 'for="report-q"' in form and 'id="report-q" type="search" name="q"' in form
    assert "<script" not in content[content.index('id="step1"') : content.index('id="step2"')]


def test_results_are_grouped_buildings_then_places_and_filter_by_name(client, signed_in):
    building = make_building("Woodward Hall")
    make_building("Atkins", "0004")
    lounge = make_resource("2nd floor lounge", building)
    make_resource("Vending", None, "")
    lot = make_lot("Woodward Lot")
    content = get(client, q="wood")
    assert content.index("Buildings") < content.index("Places")
    assert "Woodward Hall" in content and "Woodward Lot" in content
    assert "Atkins" not in content.split('id="step1"')[1].split('id="step2"')[0]
    assert (
        "Vending" not in content and "2nd floor lounge" not in content
    )  # name does not contain "wood"
    assert f'href="?target_type=building&amp;target_id={building.pk}"' in content
    assert f'href="?target_type=parking&amp;target_id={lot.pk}"' in content
    by_name = get(client, q="lounge")
    assert f'href="?target_type=resource&amp;target_id={lounge.pk}"' in by_name
    assert "Woodward Hall, floor 2" not in by_name  # (sub line is the building name and floor)
    assert "Woodward Hall · floor 2" in by_name


def test_search_matches_ignoring_case_and_a_miss_says_so(client, signed_in):
    make_building("Woodward Hall")
    assert "Woodward Hall" in get(client, q="WOODWARD")
    miss = get(client, q="zzz")
    assert "No buildings match" in miss and "No places match" in miss


def test_the_kind_chips_narrow_the_groups(client, signed_in):
    make_building("Woodward Hall")
    make_lot("Woodward Lot")
    buildings = get(client, q="wood", kind="buildings")
    assert "Woodward Hall" in buildings and "Woodward Lot" not in buildings
    parking = get(client, q="wood", kind="parking")
    assert (
        "Woodward Lot" in parking
        and "Woodward Hall" not in parking.split('id="step1"')[1].split('id="step2"')[0]
    )
    assert 'kind=parking" aria-current="true"' in parking
    assert get(client, q="wood", kind="nonsense").count("Woodward") >= 2  # unknown kind means all


def test_recent_places_come_first_for_a_signed_in_user(client, signed_in):
    older = make_building("Atkins", "0004")
    newer = make_building("Barnard", "0010")
    other = make_building("Aardvark Hall", "0001")
    Report.objects.create(
        user=signed_in, target_type="building", target_id=older.pk, description="first one ok"
    )
    Report.objects.create(
        user=signed_in, target_type="building", target_id=newer.pk, description="second one ok"
    )
    empty = get(client)
    assert "Recent places" in empty
    assert empty.index("Barnard") < empty.index("Atkins")  # newest report first
    searched = get(client, q="a")
    rows = re.findall(r'cc-picker-name">([^<]+)<', searched)
    assert rows[:2] == ["Barnard", "Atkins"] and "Aardvark Hall" in rows
    assert other.name in rows


def test_without_a_search_or_history_the_page_says_what_to_do(client, signed_in):
    content = get(client)
    assert "Type a building or place name" in content and "Recent places" not in content


def test_a_long_query_is_cut_and_html_in_it_is_escaped(client, signed_in):
    content = get(client, q='"><script>alert(1)</script>' + "x" * 200)
    assert "<script>alert" not in content
    assert len(report_picker.picker_context(signed_in, "x" * 500, "")["query"]) == 80


# --- step 2: the details form -----------------------------------------------------------------


def test_picking_a_place_fills_step_two_and_the_form_still_submits(client, signed_in):
    building = make_building()
    content = get(client, target_type="building", target_id=building.pk)
    assert "You picked" in content and "Woodward Hall" in content and "Building 0025" in content
    form = content[content.index('<form method="post"') :]
    assert f'name="target" value="building:{building.pk}"' in form
    assert 'name="description"' in form and "csrfmiddlewaretoken" in form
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
    assert (report.target_type, report.target_id, report.user) == (
        "building",
        building.pk,
        signed_in,
    )


def test_step_two_waits_for_a_place_and_says_so(client, signed_in):
    content = get(client)
    assert "Pick a place in step 1 first." in content
    assert '<form method="post"' not in content
    assert "cc-step-card--off" in content


def test_a_missing_title_keeps_the_place_and_shows_the_error(client, signed_in):
    building = make_building()
    response = client.post(
        reverse("report_new"), {"target": f"building:{building.pk}", "description": "No title."}
    )
    content = response.content.decode()
    assert response.status_code == 200 and not Report.objects.exists()
    assert 'class="errorlist"' in content
    assert f'name="target" value="building:{building.pk}"' in content  # still picked


def test_an_unknown_place_shows_the_picker_again_with_an_error(client, signed_in):
    response = client.post(
        reverse("report_new"), {"target": "resource:999999", "description": "It is broken today."}
    )
    content = response.content.decode()
    assert response.status_code == 200 and not Report.objects.exists()
    assert 'class="errorlist"' in content and "Pick a place in step 1 first." in content


def test_a_deep_link_to_a_missing_place_does_not_fill_step_two(client, signed_in):
    content = get(client, target_type="building", target_id=99999)
    assert "Pick a place in step 1 first." in content


def test_the_report_requires_sign_in_and_the_post_target_is_unchanged(client):
    response = client.get(reverse("report_new"))
    assert response.status_code == 302 and "/accounts/login/" in response["Location"]
    assert reverse("report_new") == "/reports/new/"


def test_a_buildings_contact_is_never_shown(client, signed_in):
    building = make_building()
    building.contact_name, building.contact_email = "Front Desk Person", "secret@example.edu"
    building.save()
    content = get(client, target_type="building", target_id=building.pk)
    assert "Front Desk Person" not in content and "secret@example.edu" not in content
    assert "Nothing is emailed automatically" in content


def test_an_anonymous_user_has_no_recent_places():
    from django.contrib.auth.models import AnonymousUser

    make_building()
    assert report_picker.picker_context(AnonymousUser(), "", "")["recent"] == []
    assert report_picker.picker_context(AnonymousUser(), "wood", "")["groups"][0]["rows"]

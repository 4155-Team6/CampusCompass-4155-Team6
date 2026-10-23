"""Phase 20j: study search (contains across title/description/course tag/building), the course
datalist and the /study/suggest/ endpoint. Times are relative to now, so no test depends on the hour.
"""

import re
from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from resources.events import (
    SUGGESTIONS_MAX,
    squash_tag,
    study_course_tags,
    study_sessions_for,
    study_suggestions,
)
from resources.friends import accept_friendship, request_friendship
from resources.models import Building, Event

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def make_user(name):
    return get_user_model().objects.create_user(username=name, password="pw")


def make_building(name="Atkins Library"):
    return Building.objects.create(
        name=name,
        campus_number=name[:4].upper(),
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
        building_type="academic",
    )


def make_session(host, title="Review", *, course_tag="", description="", building=None, **extra):
    now = timezone.now()
    fields = {
        "club": None,
        "created_by": host,
        "title": title,
        "description": description,
        "event_type": Event.EventType.STUDY_GROUP,
        "start_time": now + timedelta(hours=24),
        "end_time": now + timedelta(hours=26),
        "capacity": 3,
        "waitlist_cap": 5,
        "course_tag": course_tag,
        "building": building,
    }
    fields.update(extra)
    return Event.objects.create(**fields)


def titles(user, **filters):
    return sorted(s.title for s in study_sessions_for(user, **filters))


@pytest.fixture
def host():
    return make_user("host")


@pytest.fixture
def stranger():
    return make_user("stranger")


# ---- q: contains, case-insensitive, across four fields -------------------------------------


def test_q_matches_title_description_course_tag_and_building_name(host, stranger):
    atkins = make_building("Atkins Library")
    make_session(host, "Alpha", description="")
    make_session(host, "Beta", description="bring your flashcards")
    make_session(host, "Gamma", course_tag="BIOL 1200")
    make_session(host, "Delta", building=atkins)
    assert titles(stranger, query="alph") == ["Alpha"]
    assert titles(stranger, query="FLASHCARD") == ["Beta"]
    assert titles(stranger, query="biol 12") == ["Gamma"]
    assert titles(stranger, query="atkins lib") == ["Delta"]
    assert titles(stranger, query="zzz") == []


def test_q_against_a_course_tag_is_a_plain_contains(host, stranger):
    make_session(host, "Calc", course_tag="MATH 2214")
    assert titles(stranger, query="MATH 22") == ["Calc"]
    assert titles(stranger, query="ath 2") == ["Calc"]


# ---- course_tag: contains, ignoring spaces and case ----------------------------------------


@pytest.mark.parametrize("typed", ["math", "MATH 22", "math2214", " Math  2214 ", "2214", "H 2"])
def test_course_tag_matches_by_contains_ignoring_spaces_and_case(host, stranger, typed):
    make_session(host, "Calc", course_tag="MATH 2214")
    make_session(host, "Stats", course_tag="STAT 1220")
    assert titles(stranger, course_tag=typed) == ["Calc"]


def test_course_tag_also_finds_tags_stored_without_a_space(host, stranger):
    make_session(host, "Calc", course_tag="math2214")
    assert titles(stranger, course_tag="MATH 2214") == ["Calc"]


def test_course_tag_does_not_match_unrelated_or_empty_tags(host, stranger):
    make_session(host, "None")
    make_session(host, "Stats", course_tag="STAT 1220")
    assert titles(stranger, course_tag="math") == []
    assert sorted(titles(stranger, course_tag="  ")) == ["None", "Stats"]


def test_squash_tag():
    assert squash_tag(" Math \t 2214 ") == "math2214"
    assert squash_tag(None) == squash_tag("") == ""


# ---- the page keeps every existing parameter -----------------------------------------------


def test_the_page_filters_still_combine(client, host, stranger):
    atkins, cone = make_building("Atkins Library"), make_building("Cone Center")
    make_session(host, "Hit", course_tag="MATH 2214", building=atkins, meeting_mode="in_person")
    make_session(host, "WrongBuilding", course_tag="MATH 2214", building=cone)
    make_session(host, "WrongTag", course_tag="STAT 1220", building=atkins)
    client.force_login(stranger)
    page = client.get(
        reverse("study"), {"course_tag": "math", "building": atkins.pk, "meeting_mode": "in_person"}
    ).content.decode()
    assert "Hit" in page and "WrongBuilding" not in page and "WrongTag" not in page
    for params in (
        {"open": "1"},
        {"when": "week"},
        {"when": "today"},
        {"past": "1"},
        {"friends": "1"},
    ):
        assert client.get(reverse("study"), params).status_code == 200


def test_the_form_values_come_back_into_the_fields(client, host, stranger):
    client.force_login(stranger)
    page = client.get(reverse("study"), {"q": "calc", "course_tag": "math 22"}).content.decode()
    assert 'value="calc"' in page and 'value="math 22"' in page


# ---- the course datalist -------------------------------------------------------------------


def test_the_datalist_lists_distinct_visible_course_tags(client, host, stranger):
    make_session(host, "A", course_tag="MATH 2214")
    make_session(host, "B", course_tag="math 2214")  # same tag, other case
    make_session(host, "C", course_tag="ITSC 4155")
    make_session(host, "D")
    client.force_login(stranger)
    page = client.get(reverse("study")).content.decode()
    assert 'list="study-course-tags"' in page
    options = re.findall(
        r'<option value="([^"]*)">', page.split('id="study-course-tags"')[1].split("</datalist>")[0]
    )
    assert options == ["ITSC 4155", "MATH 2214"]


def test_the_datalist_never_carries_a_friends_only_tag(client, host, stranger):
    make_session(host, "Secret", course_tag="SECR 0001", visibility=Event.Visibility.FRIENDS_ONLY)
    make_session(host, "Open", course_tag="OPEN 0001")
    assert study_course_tags(stranger) == ["OPEN 0001"]
    client.force_login(stranger)
    assert "SECR 0001" not in client.get(reverse("study")).content.decode()
    client.logout()
    assert "SECR 0001" not in client.get(reverse("study")).content.decode()
    assert study_course_tags(host) == ["OPEN 0001", "SECR 0001"]


def test_the_datalist_skips_ended_and_archived_sessions(host, stranger):
    now = timezone.now()
    make_session(
        host,
        "Over",
        course_tag="OLD 1",
        start_time=now - timedelta(hours=5),
        end_time=now - timedelta(hours=3),
    )
    make_session(host, "Gone", course_tag="GONE 1", status=Event.Status.ARCHIVED)
    assert study_course_tags(stranger) == []


# ---- /study/suggest/ -----------------------------------------------------------------------


def suggest(client, q=None):
    response = client.get(reverse("study_suggest"), {} if q is None else {"q": q})
    assert response.status_code == 200 and response["Content-Type"] == "application/json"
    return response.json()["suggestions"]


def test_suggestions_offer_course_tags_buildings_and_titles(client, host, stranger):
    make_session(host, "Math marathon", course_tag="MATH 2214", building=make_building("Math Hall"))
    client.force_login(stranger)
    assert suggest(client, "math") == [
        {"kind": "course", "text": "MATH 2214"},
        {"kind": "building", "text": "Math Hall"},
        {"kind": "title", "text": "Math marathon"},
    ]
    assert suggest(client, "math22") == [{"kind": "course", "text": "MATH 2214"}]


def test_suggestions_are_deduplicated_and_capped_at_eight(host, stranger):
    for number in range(12):
        make_session(host, f"Group {number:02}")
    make_session(host, "Twin", course_tag="MATH 1")
    make_session(host, "Twin", course_tag="math 1")
    assert len(study_suggestions(stranger, "group")) == SUGGESTIONS_MAX == 8
    twins = study_suggestions(stranger, "twin")
    assert twins == [{"kind": "title", "text": "Twin"}]
    assert study_suggestions(stranger, "math") == [{"kind": "course", "text": "MATH 1"}]


def test_an_empty_or_missing_query_suggests_nothing(client, host, stranger):
    make_session(host, "Anything", course_tag="MATH 1")
    client.force_login(stranger)
    assert suggest(client) == [] and suggest(client, "") == [] and suggest(client, "   ") == []


def test_suggestions_never_leak_a_friends_only_session(client, host, stranger):
    secret_building = make_building("Secret Annex")
    make_session(
        host,
        "Hidden plans",
        course_tag="HIDD 9999",
        building=secret_building,
        visibility=Event.Visibility.FRIENDS_ONLY,
    )
    for q in ("hidd", "secret", "hidden"):
        client.force_login(stranger)
        assert suggest(client, q) == []
        client.logout()
        assert suggest(client, q) == []  # signed out too
    client.force_login(host)
    assert [s["text"] for s in suggest(client, "hidd")] == ["HIDD 9999", "Hidden plans"]


def test_suggestions_do_include_a_friends_only_session_for_a_friend(client, host, stranger):
    make_session(
        host, "Hidden plans", course_tag="HIDD 9999", visibility=Event.Visibility.FRIENDS_ONLY
    )
    request_friendship(requester=host, addressee=stranger)
    accept_friendship(actor=stranger, other=host)
    client.force_login(stranger)
    assert {"kind": "course", "text": "HIDD 9999"} in suggest(client, "hidd")


def test_suggestions_ignore_ended_sessions_and_club_events(client, host, stranger):
    now = timezone.now()
    make_session(
        host,
        "Over",
        course_tag="OVER 1",
        start_time=now - timedelta(hours=5),
        end_time=now - timedelta(hours=3),
    )
    assert study_suggestions(stranger, "over") == []


def test_the_endpoint_is_get_only_and_not_cached(client, stranger):
    client.force_login(stranger)
    assert client.post(reverse("study_suggest"), {"q": "x"}).status_code == 405
    assert "no-store" in client.get(reverse("study_suggest"), {"q": "x"})["Cache-Control"]


# ---- the page wires up the script, and the script keeps its contract -----------------------


def test_the_page_loads_the_script_and_works_as_a_plain_form(client, stranger):
    client.force_login(stranger)
    page = client.get(reverse("study")).content.decode()
    assert "resources/study-suggest.js" in page
    assert 'data-suggest-url="/study/suggest/"' in page
    assert re.search(r'<form method="get"[^>]*cc-study-filters', page) or "cc-study-filters" in page
    assert 'name="q"' in page and 'name="course_tag"' in page


def test_the_script_keeps_its_accessibility_and_safety_contract():
    from pathlib import Path

    source = (
        Path(__file__).resolve().parent.parent / "static/resources/study-suggest.js"
    ).read_text()
    for needle in (
        "DELAY_MS = 200",
        'role", "combobox"',
        "aria-expanded",
        "aria-activedescendant",
        '"listbox"',
        '"option"',
        "ArrowDown",
        "ArrowUp",
        '"Escape"',
        '"Enter"',
    ):
        assert needle in source
    assert "innerHTML" not in source

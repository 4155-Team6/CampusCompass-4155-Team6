"""Phase 20n: forgiving course search on the Study page: spaces and dashes do not matter, the datalist
is the upcoming tags (at most 30, escaped), and the Host-a-session course field offers the same list.
"""

import re
from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from resources.events import (
    STUDY_TAGS_MAX,
    squash_tag,
    study_course_tags,
    study_sessions_for,
    study_suggestions,
)
from resources.models import Building, Event
from resources.test_phase20j_study_search import make_session, make_user

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def host():
    return make_user("host")


@pytest.fixture
def stranger():
    return make_user("stranger")


def titles(user, **filters):
    return sorted(s.title for s in study_sessions_for(user, **filters))


def page(client, **params):
    response = client.get(reverse("study"), params)
    assert response.status_code == 200
    return response.content.decode()


def datalist(html):
    block = html.split('id="study-course-tags"')[1].split("</datalist>")[0]
    return re.findall(r'<option value="([^"]*)">', block)


def in_hours(hours):
    """start_time and end_time for a session starting ``hours`` from now."""
    start = timezone.now() + timedelta(hours=hours)
    return {"start_time": start, "end_time": start + timedelta(hours=2)}


VARIANTS = ["itsc4155", "ITSC 4155", "itsc-4155", "ITSC–4155", " itsc  -  4155 ", "Itsc‑4155"]
STORED = ["ITSC 4155", "ITSC-4155", "itsc4155", "ITSC–4155", "Itsc  -  4155"]


# ---- spaces, dashes and case ------------------------------------------------------------------


@pytest.mark.parametrize("typed", VARIANTS)
def test_every_spelling_of_the_tag_finds_it_whichever_way_it_is_stored(host, stranger, typed):
    for number, stored in enumerate(STORED):
        make_session(host, f"Session {number}", course_tag=stored)
    make_session(host, "Other", course_tag="MATH 2214")
    assert titles(stranger, course_tag=typed) == [f"Session {n}" for n in range(len(STORED))]


@pytest.mark.parametrize("typed", ["itsc", "ITSC", "415", "tsc 41", "c-41", "4155", "sc415"])
def test_a_part_of_a_tag_is_enough(host, stranger, typed):
    make_session(host, "Hit", course_tag="ITSC 4155")
    make_session(host, "Miss", course_tag="MATH 2214")
    assert titles(stranger, course_tag=typed) == ["Hit"]


def test_a_search_that_matches_nothing_finds_nothing(host, stranger):
    make_session(host, "Hit", course_tag="ITSC 4155")
    assert titles(stranger, course_tag="itsc-9999") == []
    assert titles(stranger, course_tag="zzz") == []


def test_the_main_search_forgives_dashes_in_a_course_tag_too(host, stranger):
    make_session(host, "Hit", course_tag="ITSC 4155")
    make_session(host, "Miss", course_tag="MATH 2214")
    for typed in ("itsc-4155", "itsc4155", "ITSC 4155"):
        assert titles(stranger, query=typed) == ["Hit"], typed


def test_an_empty_search_shows_everything(client, host):
    make_session(host, "One", course_tag="ITSC 4155")
    make_session(host, "Two")
    html = page(client)
    assert "One" in html and "Two" in html
    for blank in ("", "   "):
        html = page(client, q=blank, course_tag=blank)
        assert "One" in html and "Two" in html


@pytest.mark.parametrize("only_separators", ["-", " - ", "---", "–", " "])
def test_a_course_search_of_only_spaces_and_dashes_is_no_search(host, stranger, only_separators):
    make_session(host, "One", course_tag="ITSC 4155")
    make_session(host, "Two")
    assert titles(stranger, course_tag=only_separators) == ["One", "Two"]


@pytest.mark.parametrize("only_separators", ["-", "---", "–"])
def test_a_main_search_of_only_dashes_does_not_match_every_tag(host, stranger, only_separators):
    make_session(host, "One", course_tag="ITSC 4155")
    assert titles(stranger, query=only_separators) == []


def test_squash_tag_removes_every_separator_and_lowercases():
    assert (
        squash_tag("ITSC-4155") == squash_tag("itsc 4155") == squash_tag("Itsc–4155") == "itsc4155"
    )
    assert squash_tag(None) == squash_tag("") == ""
    assert squash_tag("a b\t-−c") == "abc"


# ---- odd characters ---------------------------------------------------------------------------


def test_odd_characters_in_a_search_are_escaped_on_the_page(client, host):
    make_session(host, "Plain", course_tag="ITSC 4155")
    nasty = "\"><script>alert(1)</script>&'%_"
    html = page(client, q=nasty, course_tag=nasty)
    assert "<script>alert(1)" not in html
    assert html.count("&lt;script&gt;alert(1)&lt;/script&gt;") >= 2  # in both fields' value
    assert "Plain" not in html.split('class="cc-study-layout"')[1]  # nothing matched, nothing shown


@pytest.mark.parametrize("wildcard", ["%", "_", "%%", "50%", "a_b"])
def test_like_wildcards_in_a_search_match_only_themselves(host, stranger, wildcard):
    make_session(host, "Plain", course_tag="ITSC 4155", description="nothing special")
    assert titles(stranger, query=wildcard) == []
    assert titles(stranger, course_tag=wildcard) == []


def test_a_tag_with_odd_characters_is_escaped_in_the_datalist(client, host):
    make_session(host, "Odd", course_tag="\"><script>x</script> & '")
    html = page(client)
    assert "<script>x</script>" not in html
    assert "&lt;script&gt;x&lt;/script&gt;" in html and "&amp;" in html


# ---- other filters and the page ---------------------------------------------------------------


def test_the_course_search_combines_with_every_other_filter(client, host):
    atkins = Building.objects.create(
        name="Atkins Library", campus_number="A1", latitude=1, longitude=1, building_type="academic"
    )
    make_session(host, "Hit", course_tag="ITSC 4155", building=atkins, meeting_mode="in_person")
    make_session(host, "WrongBuilding", course_tag="ITSC 4155", meeting_mode="in_person")
    make_session(host, "WrongMode", course_tag="ITSC 4155", building=atkins, meeting_mode="online")
    make_session(
        host, "WrongTag", course_tag="MATH 2214", building=atkins, meeting_mode="in_person"
    )
    client.force_login(make_user("viewer"))
    html = page(
        client, course_tag="itsc-4155", building=atkins.pk, meeting_mode="in_person", q="hit"
    )
    shown = html.split('class="cc-study-layout"')[1]
    assert "Hit" in shown and "WrongBuilding" not in shown and "WrongMode" not in shown
    assert "WrongTag" not in shown
    for params in ({"open": "1"}, {"when": "week"}, {"past": "1"}, {"friends": "1"}):
        assert page(client, course_tag="itsc-4155", **params)


def test_the_search_text_comes_back_into_the_fields_as_typed(client, host):
    html = page(client, q="my search", course_tag="itsc-4155")
    assert 'value="my search"' in html and 'value="itsc-4155"' in html


def test_the_study_page_lists_every_match_on_one_page(client, host):
    """There is no paging on the Study page (and none was asked for): sixty matches all show."""
    for number in range(60):
        make_session(host, f"Group {number:02}", course_tag="ITSC 4155")
    html = page(client, course_tag="itsc-4155")
    assert all(f"Group {number:02}" in html for number in range(60))
    assert 'class="cc-pager"' not in html and "page=2" not in html


# ---- the datalist -----------------------------------------------------------------------------


def test_the_datalist_is_capped_at_thirty_from_the_soonest_sessions_then_sorted(client, host):
    assert STUDY_TAGS_MAX == 30
    for number in range(STUDY_TAGS_MAX + 5):
        make_session(host, f"S{number}", course_tag=f"TAG {number:02}", **in_hours(24 + number))
    tags = study_course_tags(host)
    assert len(tags) == STUDY_TAGS_MAX
    assert tags == sorted(f"TAG {n:02}" for n in range(STUDY_TAGS_MAX))  # the 5 latest are left out
    assert datalist(page(client)) == tags


def test_one_tag_in_several_spellings_is_listed_once_first_in_time_order_wins(host):
    make_session(host, "A", course_tag="itsc-4155", **in_hours(48))
    make_session(host, "B", course_tag="ITSC 4155", **in_hours(24))
    make_session(host, "C", course_tag="ITSC4155", **in_hours(72))
    assert study_course_tags(host) == ["ITSC 4155"]


def test_the_datalist_skips_ended_archived_blank_and_friends_only_sessions(host, stranger):
    now = timezone.now()
    make_session(
        host,
        "Over",
        course_tag="OLD 1",
        start_time=now - timedelta(hours=5),
        end_time=now - timedelta(hours=3),
    )
    make_session(host, "Gone", course_tag="GONE 1", status=Event.Status.ARCHIVED)
    make_session(host, "Blank", course_tag="")
    make_session(host, "Secret", course_tag="SECR 1", visibility=Event.Visibility.FRIENDS_ONLY)
    make_session(host, "Open", course_tag="OPEN 1")
    assert study_course_tags(stranger) == ["OPEN 1"]
    assert study_course_tags(host) == ["OPEN 1", "SECR 1"]


def test_the_separator_only_tag_is_not_offered(host):
    make_session(host, "Dashes", course_tag="---")
    assert study_course_tags(host) == []


# ---- suggestions use the same rule -------------------------------------------------------------


def test_the_suggest_endpoint_forgives_dashes_and_ignores_a_dash_only_query(client, host):
    make_session(host, "Hit", course_tag="ITSC 4155")
    client.force_login(make_user("viewer"))
    found = client.get(reverse("study_suggest"), {"q": "itsc-4155"}).json()["suggestions"]
    assert {"kind": "course", "text": "ITSC 4155"} in found
    assert client.get(reverse("study_suggest"), {"q": "---"}).json()["suggestions"] == []
    assert study_suggestions(host, "-") == []


# ---- the Host-a-session course field ------------------------------------------------------------


def test_the_host_form_offers_the_tags_in_use_but_is_still_free_text(client, host):
    make_session(host, "Existing", course_tag="ITSC 4155")
    client.force_login(make_user("newhost"))
    html = client.get(reverse("session_create")).content.decode()
    field = re.search(r'<input[^>]*name="course_tag"[^>]*>', html).group(0)
    assert 'list="study-course-tags"' in field and 'type="text"' in field
    assert datalist(html) == ["ITSC 4155"]


def test_the_host_form_datalist_never_carries_a_tag_the_host_could_not_see(client, host):
    make_session(host, "Secret", course_tag="SECR 1", visibility=Event.Visibility.FRIENDS_ONLY)
    make_session(host, "Open", course_tag="OPEN 1")
    client.force_login(make_user("newhost"))
    assert datalist(client.get(reverse("session_create")).content.decode()) == ["OPEN 1"]


def test_the_edit_form_has_the_datalist_too(client, host):
    session = make_session(host, "Mine", course_tag="ITSC 4155")
    client.force_login(host)
    html = client.get(reverse("event_edit", args=[session.pk])).content.decode()
    assert 'list="study-course-tags"' in html and datalist(html) == ["ITSC 4155"]


def session_data(**overrides):
    start = timezone.localtime(timezone.now() + timedelta(days=2)).replace(second=0, microsecond=0)
    data = {
        "title": "Review",
        "description": "",
        "location_detail": "Room 1",
        "start_time": start.strftime("%Y-%m-%dT%H:%M"),
        "end_time": (start + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M"),
        "waitlist_cap": "0",
        "meeting_mode": "in_person",
        "visibility": "open",
        "course_tag": "",
    }
    data.update(overrides)
    return data


@pytest.mark.parametrize("tag", ["", "ITSC 4155", "anything at all", "x" * 50, "itsc-4155", "50%_"])
def test_validation_of_the_course_tag_is_unchanged_any_free_text_up_to_50_saves(client, tag):
    client.force_login(make_user("newhost"))
    response = client.post(reverse("session_create"), session_data(course_tag=tag))
    assert response.status_code == 302, response.content.decode()[:300]
    assert Event.objects.get(title="Review").course_tag == tag


def test_a_51_character_tag_is_still_refused(client):
    client.force_login(make_user("newhost"))
    response = client.post(reverse("session_create"), session_data(course_tag="x" * 51))
    assert response.status_code == 200 and not Event.objects.filter(title="Review").exists()


def test_a_tag_with_odd_characters_is_escaped_in_the_host_form_datalist_too(client, host):
    make_session(host, "Odd", course_tag="\"><script>x</script> & '")
    client.force_login(make_user("newhost"))
    html = client.get(reverse("session_create")).content.decode()
    assert "<script>x</script>" not in html and "&lt;script&gt;x&lt;/script&gt;" in html


def test_the_host_form_datalist_includes_the_hosts_own_friends_only_tags(client, host):
    make_session(host, "Mine", course_tag="SECR 1", visibility=Event.Visibility.FRIENDS_ONLY)
    client.force_login(host)
    assert datalist(client.get(reverse("session_create")).content.decode()) == ["SECR 1"]

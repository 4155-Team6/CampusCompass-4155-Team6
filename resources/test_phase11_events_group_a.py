"""Group A, Phase 11 tasks 3-6 (docs/pipeline/group-a/09-phase11-13-group-a-plan.md):
past events, the map's include_past, and Add to calendar (.ics and Google link).
Its own file so it does not conflict with test_phase11_group_a.py."""

import itertools
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from resources.calendar_links import add_to_calendar_links, event_ics, google_calendar_url
from resources.clubs import approve_club, register_club
from resources.events import past_events_for, upcoming_events_for, visible_events_for
from resources.models import Building, ClubMembership, Event
from resources.views import map_payload

User = get_user_model()
_counter = itertools.count(1)


@pytest.fixture
def building(db):
    return Building.objects.create(
        name="Atkins",
        campus_number="0004",
        latitude=Decimal("35.305808"),
        longitude=Decimal("-80.732184"),
        building_type="academic",
    )


@pytest.fixture
def club(db):
    president = User.objects.create_user(username="pres")
    admin = User.objects.create_user(username="siteadmin")
    club = register_club(user=president, name="Chess Club")
    approve_club(club, approved_by=admin)
    return club


def make_event(club, *, building=None, ends_in_hours=-24, duration_hours=1, **overrides):
    end = timezone.now() + timedelta(hours=ends_in_hours)
    fields = {
        "club": club,
        "created_by": User.objects.create_user(username=f"creator-{next(_counter)}"),
        "title": "Event",
        "start_time": end - timedelta(hours=duration_hours),
        "end_time": end,
        "building": building,
    }
    fields.update(overrides)
    return Event.objects.create(**fields)


# --- T3 past_events_for / upcoming_events_for -----------------------------------


def test_past_event_is_past_not_upcoming_and_status_is_unchanged(club):
    event = make_event(club, ends_in_hours=-24)
    assert event in past_events_for(None)
    assert event not in upcoming_events_for(None)
    event.refresh_from_db()
    assert event.status == Event.Status.ACTIVE


def test_event_ending_exactly_now_is_upcoming_not_past(club):
    now = timezone.now()
    event = make_event(club, end_time=now, start_time=now - timedelta(hours=1))
    assert event in upcoming_events_for(None, now=now)
    assert event not in past_events_for(None, now=now)


def test_cancelled_past_event_needs_include_cancelled(club):
    event = make_event(club, status=Event.Status.CANCELLED)
    assert event not in past_events_for(None)
    assert event in past_events_for(None, include_cancelled=True)


def test_archived_past_event_is_past_and_archived_future_event_is_in_neither(club):
    ended = make_event(club, status=Event.Status.ARCHIVED, ends_in_hours=-24)
    future = make_event(club, status=Event.Status.ARCHIVED, ends_in_hours=24)
    assert ended in past_events_for(None)
    assert future not in past_events_for(None)
    assert future not in upcoming_events_for(None)
    assert ended not in upcoming_events_for(None)


def test_members_only_past_event_visible_to_active_member_only(club):
    event = make_event(club, members_only=True)
    outsider = User.objects.create_user(username="outsider")
    member = User.objects.create_user(username="member")
    ClubMembership.objects.create(user=member, club=club, status=ClubMembership.Status.ACTIVE)
    assert event not in past_events_for(outsider)
    assert event not in past_events_for(None)
    assert event in past_events_for(member)


def test_friends_only_past_session_visible_to_host_only(db):
    host = User.objects.create_user(username="host")
    other = User.objects.create_user(username="other")
    session = make_event(
        None,
        created_by=host,
        event_type=Event.EventType.STUDY_GROUP,
        visibility=Event.Visibility.FRIENDS_ONLY,
    )
    assert session in past_events_for(host)
    assert session not in past_events_for(other)
    assert session not in past_events_for(None)


# --- T4 map_payload include_past --------------------------------------------------


def test_map_payload_default_has_no_past_events_and_new_keys(club, building):
    make_event(club, building=building, ends_in_hours=-24)
    upcoming = make_event(club, building=building, ends_in_hours=48, title="Soon")
    payload = map_payload()
    assert payload["include_past"] is False
    assert [e["id"] for e in payload["events"]] == [upcoming.id]
    entry = payload["events"][0]
    assert set(entry) == {
        "id",
        "title",
        "club_name",
        "building_id",
        "start_time",
        "end_time",
        "is_past",
        "detail_url",
    }
    assert entry["is_past"] is False
    assert entry["end_time"] == upcoming.end_time.isoformat()


def test_map_payload_include_past_window_cancelled_and_ordering(club, building):
    three_days = make_event(club, building=building, ends_in_hours=-72, title="three days")
    one_day = make_event(club, building=building, ends_in_hours=-24, title="one day")
    make_event(club, building=building, ends_in_hours=-24 * 8, title="eight days")
    make_event(
        club, building=building, ends_in_hours=-24, title="cancelled", status=Event.Status.CANCELLED
    )
    make_event(club, building=None, ends_in_hours=-24, title="no building")
    soon = make_event(club, building=building, ends_in_hours=48, title="soon")
    payload = map_payload(include_past=True)
    assert payload["include_past"] is True
    assert [e["id"] for e in payload["events"]] == [soon.id, one_day.id, three_days.id]
    assert [e["is_past"] for e in payload["events"]] == [False, True, True]


def test_map_payload_include_past_respects_viewer_visibility(club, building):
    hidden = make_event(club, building=building, ends_in_hours=-24, members_only=True)
    assert hidden.id not in [e["id"] for e in map_payload(viewer=None, include_past=True)["events"]]
    member = User.objects.create_user(username="member")
    ClubMembership.objects.create(user=member, club=club, status=ClubMembership.Status.ACTIVE)
    assert hidden.id in [e["id"] for e in map_payload(viewer=member, include_past=True)["events"]]


# --- T5 .ics and Google link -------------------------------------------------------

EASTERN = ZoneInfo("America/New_York")
EVENT_URL = "https://campus.example/events/1/"


def local_event(club, *, start, end=None, **overrides):
    """An event at a given America/New_York wall-clock time (one hour long by default)."""
    return make_event(
        club,
        start_time=start,
        end_time=end or start + timedelta(hours=1),
        **overrides,
    )


def unfold(ics):
    """Undo RFC 5545 folding and split into content lines (also asserts CRLF)."""
    assert ics.endswith("\r\n")
    assert "\n" not in ics.replace("\r\n", "")
    return ics.replace("\r\n ", "").split("\r\n")[:-1]


def test_ics_has_required_structure_and_no_method_or_organizer(club, building):
    event = local_event(
        club, start=datetime(2026, 10, 20, 14, 0, tzinfo=EASTERN), building=building
    )
    lines = unfold(event_ics(event, event_url=EVENT_URL, now=datetime(2026, 10, 1, tzinfo=EASTERN)))
    assert lines[:5] == [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Campus Compass//Events//EN",
        "CALSCALE:GREGORIAN",
        "BEGIN:VEVENT",
    ]
    assert lines[-2:] == ["END:VEVENT", "END:VCALENDAR"]
    assert not [line for line in lines if line.startswith(("METHOD", "ORGANIZER", "ATTENDEE"))]
    assert "LOCATION:Atkins" in lines
    assert f"URL:{EVENT_URL}" in lines
    assert "DESCRIPTION:Hosted by Chess Club" in lines


def test_ics_times_are_utc_and_follow_daylight_saving(club):
    before_dst_change = local_event(club, start=datetime(2026, 10, 20, 14, 0, tzinfo=EASTERN))
    ics = event_ics(before_dst_change, event_url=EVENT_URL)
    assert "DTSTART:20261020T180000Z\r\n" in ics
    assert "DTEND:20261020T190000Z\r\n" in ics
    after = local_event(club, start=datetime(2026, 11, 2, 14, 0, tzinfo=EASTERN))
    assert "DTSTART:20261102T190000Z\r\n" in event_ics(after, event_url=EVENT_URL)


def test_ics_escapes_text_and_folds_at_75_octets(club):
    title = 'Chess, "Open" Night; bring boards\nsecond line ' + "caf\u00e9 " * 25
    event = local_event(club, start=datetime(2026, 10, 20, 14, 0, tzinfo=EASTERN), title=title)
    ics = event_ics(event, event_url=EVENT_URL)
    assert ics.endswith("\r\n")
    physical = ics.split("\r\n")[:-1]
    assert all(len(line.encode("utf-8")) <= 75 for line in physical)
    summary = next(line for line in unfold(ics) if line.startswith("SUMMARY:"))
    assert "\\," in summary and "\\;" in summary and "\\n" in summary
    assert "\n" not in summary
    # Folding never splits a multi-byte character.
    ics.encode("utf-8").decode("utf-8")
    assert "caf\u00e9" in summary


def test_ics_for_online_study_session_without_club_or_building(db):
    host = User.objects.create_user(username="host")
    session = make_event(
        None,
        created_by=host,
        event_type=Event.EventType.STUDY_GROUP,
        external_link="https://zoom.example/j/123",
        location_detail="",
        building=None,
    )
    lines = unfold(event_ics(session, event_url=EVENT_URL))
    assert "LOCATION:https://zoom.example/j/123" in lines
    assert not [line for line in lines if line.startswith("ORGANIZER")]
    assert any(line.startswith("DESCRIPTION:Study session") for line in lines)


def test_ics_uid_is_stable_and_dtstamp_follows_the_event_not_the_download(club):
    event = local_event(club, start=datetime(2026, 10, 20, 14, 0, tzinfo=EASTERN))
    first = event_ics(event, event_url=EVENT_URL, now=datetime(2026, 10, 1, 12, 0, tzinfo=EASTERN))
    second = event_ics(event, event_url=EVENT_URL, now=datetime(2026, 10, 2, 12, 0, tzinfo=EASTERN))
    uid = f"UID:event-{event.pk}@campus-compass\r\n"
    assert uid in first and uid in second
    # DTSTAMP is when the event last changed (here: created), so two downloads agree.
    assert first == second
    stamp = event.created_at.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    assert f"DTSTAMP:{stamp}\r\n" in first and f"LAST-MODIFIED:{stamp}\r\n" in first


def test_ics_status_confirmed_and_cancelled(club):
    event = local_event(club, start=datetime(2026, 10, 20, 14, 0, tzinfo=EASTERN))
    assert "STATUS:CONFIRMED\r\n" in event_ics(event, event_url=EVENT_URL)
    event.status = Event.Status.CANCELLED
    assert "STATUS:CANCELLED\r\n" in event_ics(event, event_url=EVENT_URL)


def test_ics_contains_no_user_identity(club):
    event = local_event(club, start=datetime(2026, 10, 20, 14, 0, tzinfo=EASTERN))
    ics = event_ics(event, event_url=EVENT_URL)
    assert event.created_by.username not in ics
    assert "@" not in ics.replace("@campus-compass", "")


def test_google_calendar_url_parses_and_truncates_details(club, building):
    event = local_event(
        club,
        start=datetime(2026, 10, 20, 14, 0, tzinfo=EASTERN),
        building=building,
        description="x" * 5000,
    )
    url = google_calendar_url(event, event_url=EVENT_URL)
    parts = urlsplit(url)
    query = parse_qs(parts.query)
    assert parts.netloc == "calendar.google.com"
    assert query["action"] == ["TEMPLATE"]
    assert query["dates"] == ["20261020T180000Z/20261020T190000Z"]
    assert len(query["details"][0]) <= 1000
    assert query["details"][0].endswith(EVENT_URL)
    assert query["location"] == ["Atkins"]
    assert query["text"] == ["Event"]


def test_ics_escapes_a_backslash(club):
    event = local_event(
        club, start=datetime(2026, 10, 20, 14, 0, tzinfo=EASTERN), title="Path C:\\temp"
    )
    assert "SUMMARY:Path C:\\\\temp\r\n" in event_ics(event, event_url=EVENT_URL)


# --- T6 download endpoint and add_to_calendar_links ------------------------------


def test_ics_download_for_a_visible_club_event(club, building, client):
    event = make_event(club, building=building, ends_in_hours=48, title="Chess Night")
    response = client.get(reverse("event_ics", args=[event.pk]))
    assert response.status_code == 200
    assert response["Content-Type"] == "text/calendar; charset=utf-8"
    assert response["Content-Disposition"] == 'attachment; filename="chess-night.ics"'
    assert response.content.decode().startswith("BEGIN:VCALENDAR\r\n")
    assert f"/events/{event.pk}/" in response.content.decode()


def test_ics_download_filename_falls_back_when_title_has_no_ascii(club, client):
    event = make_event(club, ends_in_hours=48, title="中文")
    response = client.get(reverse("event_ics", args=[event.pk]))
    assert 'filename="campus-compass-event.ics"' in response["Content-Disposition"]


def test_ics_download_hidden_event_and_missing_event_are_404(club, client):
    hidden = make_event(club, ends_in_hours=48, members_only=True)
    assert client.get(reverse("event_ics", args=[hidden.pk])).status_code == 404
    assert client.get(reverse("event_ics", args=[999999])).status_code == 404


def test_ics_download_for_clubless_session_requires_sign_in(db, client):
    host = User.objects.create_user(username="host")
    session = make_event(None, created_by=host, event_type=Event.EventType.STUDY_GROUP)
    url = reverse("event_ics", args=[session.pk])
    response = client.get(url)
    assert response.status_code == 302
    assert response["Location"].startswith(reverse("login"))
    assert f"next={url}" in response["Location"]
    client.force_login(host)
    assert client.get(url).status_code == 200


def test_ics_download_serves_cancelled_events_and_rejects_post(club, client):
    event = make_event(club, ends_in_hours=48, status=Event.Status.CANCELLED)
    url = reverse("event_ics", args=[event.pk])
    assert "STATUS:CANCELLED" in client.get(url).content.decode()
    assert client.post(url).status_code == 405


def test_add_to_calendar_links_run_no_queries(club, building, rf, django_assert_num_queries):
    for _ in range(20):
        make_event(club, building=building, ends_in_hours=48)
    events = list(visible_events_for(None))
    request = rf.get("/")
    with django_assert_num_queries(0):
        links = [add_to_calendar_links(event, request=request) for event in events]
    assert len(links) == 20
    assert links[0]["ics_url"] == f"http://testserver/events/{events[0].pk}/calendar.ics"
    assert links[0]["google_url"].startswith("https://calendar.google.com/calendar/render?")


# --- Tester round 1: BUG-4 (control characters) and DTEND guard ----------------


def test_ics_drops_del_and_c1_and_turns_line_separators_into_escaped_newlines(club):
    title = "A\x7fB\x85C\u2028D\u2029E\x00F\x1fG\tH"
    start = datetime(2026, 10, 20, 14, 0, tzinfo=EASTERN)
    # Unsaved: Postgres itself refuses NUL in a text column.
    event = Event(club=club, title=title, start_time=start, end_time=start + timedelta(hours=1))
    ics = event_ics(event, event_url=EVENT_URL)
    summary = next(line for line in unfold(ics) if line.startswith("SUMMARY:"))
    assert summary == "SUMMARY:AB\\nC\\nD\\nEFG\tH"
    for char in ("\x7f", "\x85", " ", " ", "\x00", "\x1f"):
        assert char not in ics


def test_ics_omits_dtend_when_end_is_not_after_start(club):
    start = datetime(2026, 10, 20, 14, 0, tzinfo=EASTERN)
    for end in (start, start - timedelta(hours=1)):
        event = local_event(club, start=start, end=end)
        ics = event_ics(event, event_url=EVENT_URL)
        assert "DTSTART:" in ics and "DTEND" not in ics
        assert "dates=20261020T180000Z%2F20261020T180000Z" in google_calendar_url(
            event, event_url=EVENT_URL
        ).replace("/", "%2F")


def test_ics_includes_dtend_when_end_is_after_start(club):
    event = local_event(club, start=datetime(2026, 10, 20, 14, 0, tzinfo=EASTERN))
    assert "DTEND:20261020T190000Z\r\n" in event_ics(event, event_url=EVENT_URL)


# --- Tester round 1: BUG-5 (event in progress) ---------------------------------


def _in_progress(club, building):
    now = timezone.now()
    return make_event(
        club,
        building=building,
        start_time=now - timedelta(hours=1),
        end_time=now + timedelta(hours=1),
        title="Live now",
    )


def test_in_progress_event_is_upcoming_not_past_on_the_helpers(club, building):
    event = _in_progress(club, building)
    assert event in upcoming_events_for(None)
    assert event not in past_events_for(None)


@pytest.mark.parametrize("include_past", [False, True])
def test_in_progress_event_is_on_the_map_and_not_flagged_past(club, building, include_past):
    event = _in_progress(club, building)
    entries = map_payload(include_past=include_past)["events"]
    entry = next(e for e in entries if e["id"] == event.id)
    assert entry["is_past"] is False

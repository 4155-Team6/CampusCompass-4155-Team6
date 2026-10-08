"""Group B's Phase 7A event shells (10-phase7-plan.md, Phase 7A): the event
display helpers, the event form and its posting gate, the "Post an event"
entry points, the Events tab layout and the dormant map event layer.

Group A's Event model doesn't exist yet, so the helpers are tested on plain
objects shaped like ``seed_demo_data.EVENTS`` (the fixture itself is not
imported or seeded). Users have no password (force_login), which keeps the
suite fast.
"""

import datetime
import json
import re
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from resources.clubs import seed_default_roles
from resources.event_display import (
    EVENT_MAP_WINDOW,
    capacity_text,
    day_label,
    group_by_day,
    in_map_window,
    location_text,
    time_parts,
)
from resources.event_forms import EventForm
from resources.models import Building, Club, ClubMembership

UTC = datetime.UTC

# The fields of seed_demo_data.EVENTS that matter for display, copied here
# rather than imported so these tests don't depend on the seed file.
EVENTS_SHAPE = [
    {"title": "Intro to Arduino Workshop", "start_offset_days": 2, "duration_hours": 2, "status": "active"},
    {"title": "Robotics Officer Planning Meeting", "start_offset_days": 1, "duration_hours": 1, "status": "active"},
    {"title": "Crowders Mountain Day Hike", "start_offset_days": 6, "duration_hours": 6, "status": "active"},
    {"title": "Gear Swap & Info Session", "start_offset_days": -5, "duration_hours": 2, "status": "active"},
    {"title": "Monthly Potluck", "start_offset_days": 4, "duration_hours": 2, "status": "active"},
    {"title": "Weekly Debate Night", "start_offset_days": 1, "duration_hours": 1, "status": "active"},
    {"title": "Regional Tournament Watch Party", "start_offset_days": 12, "duration_hours": 3, "status": "active"},
    {"title": "Campus Cleanup Day", "start_offset_days": 3, "duration_hours": 3, "status": "active"},
    {"title": "Composting 101", "start_offset_days": -10, "duration_hours": 1, "status": "active"},
    {"title": "Knife Skills Class", "start_offset_days": 7, "duration_hours": 2, "status": "cancelled"},
]  # fmt: skip


def _event(start, hours=1, status="active", title="Event"):
    return SimpleNamespace(
        title=title,
        start_time=start,
        end_time=start + datetime.timedelta(hours=hours),
        status=status,
    )


def _from_fixture(entry, now):
    start = now + datetime.timedelta(days=entry["start_offset_days"])
    return _event(start, entry["duration_hours"], entry["status"], entry["title"])


def _local(*args):
    return timezone.make_aware(datetime.datetime(*args))


def _main(content):
    return content[content.index("<main>") : content.index("</main>")]


# --- Display helpers ---------------------------------------------------------


@pytest.mark.parametrize(
    "kwargs, expected",
    [
        ({"capacity": None, "waitlist_cap": 0, "registered_count": 4}, "no cap"),
        ({"capacity": 30, "waitlist_cap": 10, "registered_count": 12}, "12 of 30 going"),
        ({"capacity": 20, "waitlist_cap": 0, "registered_count": 20}, "full"),
        (
            {"capacity": 30, "waitlist_cap": 10, "registered_count": 30, "waitlisted_count": 3},
            "full, 3 on waitlist",
        ),
        (
            {"capacity": 30, "waitlist_cap": 10, "registered_count": 30, "waitlisted_count": 10},
            "full, waitlist full",
        ),
        (
            {"capacity": 30, "waitlist_cap": 10, "registered_count": 30, "status": "cancelled"},
            "Cancelled",
        ),
        ({"capacity": None, "waitlist_cap": 0, "registered_count": 0, "status": "cancelled"}, "Cancelled"),
        ({"capacity": 30, "waitlist_cap": 0, "registered_count": 31}, "full"),
        ({"capacity": 30, "waitlist_cap": 5, "registered_count": 9, "ended": True}, "9 went"),
    ],
)  # fmt: skip
def test_capacity_text(kwargs, expected):
    kwargs.setdefault("waitlisted_count", 0)
    assert capacity_text(**kwargs) == expected


def test_in_map_window_edges():
    now = datetime.datetime(2026, 10, 14, 16, 0, tzinfo=UTC)
    hour = datetime.timedelta(hours=1)
    assert EVENT_MAP_WINDOW == datetime.timedelta(days=7)
    start = now + datetime.timedelta(days=6, hours=23)
    assert in_map_window(start, start + hour, "active", now)
    start = now + datetime.timedelta(days=7, minutes=1)
    assert not in_map_window(start, start + hour, "active", now)
    assert in_map_window(now - hour, now + hour, "active", now)  # ongoing
    assert not in_map_window(now - hour, now - datetime.timedelta(minutes=1), "active", now)
    assert not in_map_window(now + hour, now + 2 * hour, "cancelled", now)
    assert not in_map_window(now + hour, now + 2 * hour, "archived", now)


def test_in_map_window_over_the_events_fixture_shape():
    now = datetime.datetime(2026, 10, 14, 16, 0, tzinfo=UTC)
    shown = {}
    for entry in EVENTS_SHAPE:
        event = _from_fixture(entry, now)
        shown[entry["title"]] = in_map_window(event.start_time, event.end_time, event.status, now)
    on_map = sorted(entry["start_offset_days"] for entry in EVENTS_SHAPE if shown[entry["title"]])
    assert on_map == [1, 1, 2, 3, 4, 6]
    for title in (
        "Regional Tournament Watch Party",
        "Gear Swap & Info Session",
        "Composting 101",
        "Knife Skills Class",
    ):
        assert not shown[title]


def test_day_labels():
    today = datetime.date(2026, 10, 14)
    assert day_label(today, today) == "Today · Wed 14 Oct"
    assert day_label(datetime.date(2026, 10, 15), today) == "Tomorrow · Thu 15 Oct"
    assert day_label(datetime.date(2026, 10, 16), today) == "Fri 16 Oct"
    assert day_label(datetime.date(2026, 10, 13), today) == "Tue 13 Oct"
    assert day_label(datetime.date(2025, 10, 16), today) == "Thu 16 Oct 2025"


def test_group_by_day_ascending_and_newest_first():
    today = datetime.date(2026, 10, 14)
    evening = _event(_local(2026, 10, 14, 18, 0), title="Evening")
    later = _event(_local(2026, 10, 14, 19, 30), title="Later")
    lunch = _event(_local(2026, 10, 16, 12, 0), title="Lunch")

    groups = group_by_day([lunch, later, evening], today)
    assert [g.label for g in groups] == ["Today · Wed 14 Oct", "Fri 16 Oct"]
    assert [[e.title for e in g.events] for g in groups] == [["Evening", "Later"], ["Lunch"]]

    newest = group_by_day([evening, lunch, later], today, newest_first=True)
    assert [g.label for g in newest] == ["Fri 16 Oct", "Today · Wed 14 Oct"]
    assert [[e.title for e in g.events] for g in newest] == [["Lunch"], ["Later", "Evening"]]


def test_group_by_day_uses_campus_local_dates():
    # 01:30 UTC on 15 Oct is 21:30 on 14 Oct in Charlotte (EDT).
    late = _event(datetime.datetime(2026, 10, 15, 1, 30, tzinfo=UTC))
    (group,) = group_by_day([late], datetime.date(2026, 10, 14))
    assert group.day == datetime.date(2026, 10, 14)


def test_location_text():
    assert location_text("Woodward Hall", "130") == "Woodward Hall 130"
    assert location_text("Woodward Hall", "") == "Woodward Hall"
    assert location_text(None, "West Main Quad") == "West Main Quad"
    assert location_text(None, "") == "Location to be announced"
    assert location_text("", "  ") == "Location to be announced"


def test_time_parts_in_campus_time_across_dst():
    assert settings.TIME_ZONE == "America/New_York"
    assert time_parts(datetime.datetime(2026, 10, 14, 22, 0, tzinfo=UTC)) == ("6:00", "PM")
    assert time_parts(datetime.datetime(2026, 11, 10, 23, 0, tzinfo=UTC)) == ("6:00", "PM")
    assert time_parts(datetime.datetime(2026, 10, 14, 13, 30, tzinfo=UTC)) == ("9:30", "AM")


# --- Event form --------------------------------------------------------------


@pytest.mark.django_db
def test_event_form_fields_labels_and_input_types():
    club = Club(name="Robotics")
    Building.objects.create(
        name="Woodward Hall",
        campus_number="0025",
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
    )
    form = EventForm(club=club)
    assert list(form.fields) == [
        "title",
        "description",
        "building",
        "location_detail",
        "start_time",
        "end_time",
        "capacity",
        "waitlist_cap",
        "members_only",
    ]
    choices = [label for _value, label in form.fields["building"].choices]
    assert choices == ["No building — outdoor or off-site", "Woodward Hall (0025)"]
    assert "Robotics" in form.fields["members_only"].label
    assert form.fields["capacity"].help_text == "Leave blank for no cap"
    html = str(form["start_time"])
    assert 'type="datetime-local"' in html


@pytest.mark.django_db
def test_event_form_reads_times_in_campus_time_and_checks_only_types():
    data = {
        "title": "Demo Night",
        "start_time": "2026-10-14T18:00",
        "end_time": "2026-10-14T20:00",
        "capacity": "30",
        "waitlist_cap": "5",
    }
    form = EventForm(data)
    assert form.is_valid(), form.errors
    assert form.cleaned_data["start_time"] == datetime.datetime(2026, 10, 14, 22, 0, tzinfo=UTC)
    assert form.cleaned_data["capacity"] == 30
    assert form.cleaned_data["building"] is None

    assert not EventForm({**data, "capacity": "-1"}).is_valid()
    # End before start is Group A's rule (A-E8), not the form's.
    assert EventForm({**data, "end_time": "2026-10-14T17:00"}).is_valid()


# --- Posting gate and entry points ------------------------------------------


def _club_with_roles(name="Robotics", status=Club.Status.APPROVED):
    """A club with one active member per role rank, plus a requester and an outsider."""
    club = Club.objects.create(name=name, status=status)
    seed_default_roles(club)
    User = get_user_model()
    people = {}
    for key, rank in (
        ("president", 1),
        ("vice", 2),
        ("officer", 3),
        ("treasurer", 4),
        ("member", 5),
    ):
        user = User.objects.create_user(username=f"{key}-{club.pk}")
        ClubMembership.objects.create(
            user=user, club=club, role=club.roles.get(rank=rank), status="active"
        )
        people[key] = user
    requester = User.objects.create_user(username=f"requester-{club.pk}")
    ClubMembership.objects.create(user=requester, club=club, role=None, status="requested")
    people["requester"] = requester
    people["outsider"] = User.objects.create_user(username=f"outsider-{club.pk}")
    return club, people


@pytest.mark.django_db
@pytest.mark.parametrize(
    "viewer, status",
    [
        ("president", 200),
        ("vice", 200),
        ("officer", 200),
        ("treasurer", 403),
        ("member", 403),
        ("requester", 403),
        ("outsider", 403),
    ],
)
def test_event_form_is_gated_by_group_ds_can_post_events(client, viewer, status):
    club, people = _club_with_roles()
    client.force_login(people[viewer])
    response = client.get(reverse("event_create", args=[club.pk]))
    assert response.status_code == status


@pytest.mark.django_db
def test_event_form_layout_is_complete_but_cannot_be_sent(client):
    club, people = _club_with_roles()
    client.force_login(people["president"])
    content = _main(client.get(reverse("event_create", args=[club.pk])).content.decode())
    for name in (
        "title",
        "description",
        "building",
        "location_detail",
        "start_time",
        "end_time",
        "capacity",
        "waitlist_cap",
        "members_only",
    ):
        assert f'name="{name}"' in content
    assert content.count('type="datetime-local"') == 2
    assert "<fieldset disabled>" in content
    assert '<button type="button" class="cc-button" disabled>Post event</button>' in content
    assert "<form" not in content
    assert "Coming soon: posting events opens once club events launch." in content
    assert "Members only: hidden from students who aren&#x27;t in Robotics" in content


@pytest.mark.django_db
def test_event_form_anonymous_pending_and_post(client):
    club, people = _club_with_roles()
    pending, pending_people = _club_with_roles(name="Culinary", status=Club.Status.PENDING)
    url = reverse("event_create", args=[club.pk])

    response = client.get(url)
    assert response.status_code == 302
    assert response.url == f"/accounts/login/?next={url}"
    assert client.post(url).status_code == 405

    client.force_login(pending_people["president"])
    assert client.get(reverse("event_create", args=[pending.pk])).status_code == 404
    assert client.get(reverse("event_create", args=[999999])).status_code == 404

    client.force_login(people["president"])
    assert client.post(url, {"title": "x"}).status_code == 405


@pytest.mark.django_db
@pytest.mark.parametrize(
    "viewer, sees_link",
    [
        (None, False),
        ("president", True),
        ("officer", True),
        ("treasurer", False),
        ("member", False),
        ("outsider", False),
    ],
)
def test_club_page_post_an_event_link_follows_the_gate(client, viewer, sees_link):
    club, people = _club_with_roles()
    if viewer:
        client.force_login(people[viewer])
    content = _main(client.get(reverse("club_detail", args=[club.pk])).content.decode())
    link = f'href="{reverse("event_create", args=[club.pk])}"'
    assert (link in content) is sees_link
    assert ("Post an event" in content) is sees_link
    assert "Club events are coming soon." in content


@pytest.mark.django_db
def test_profile_shows_post_an_event_only_for_clubs_the_user_can_post_for(client):
    robotics, people = _club_with_roles()
    debate = Club.objects.create(name="Debate", status=Club.Status.APPROVED)
    seed_default_roles(debate)
    president = people["president"]
    ClubMembership.objects.create(
        user=president, club=debate, role=debate.roles.get(rank=5), status="active"
    )
    client.force_login(president)
    content = _main(client.get(reverse("profile")).content.decode())
    assert f'href="{reverse("event_create", args=[robotics.pk])}"' in content
    assert f'href="{reverse("event_create", args=[debate.pk])}"' not in content

    client.force_login(people["treasurer"])
    assert "Post an event" not in _main(client.get(reverse("profile")).content.decode())


# --- Events tab shell ---------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize("signed_in", [False, True])
def test_events_tab_has_chips_search_sort_and_an_empty_state(client, signed_in):
    if signed_in:
        client.force_login(get_user_model().objects.create_user(username="events-viewer"))
    response = client.get(reverse("events"))
    assert response.status_code == 200
    content = response.content.decode()
    nav = content[content.index('<nav class="cc-nav"') : content.index("</nav>")]
    assert nav.count('class="cc-tab"') == 4
    assert 'href="/events/" aria-current="page"' in nav
    main = _main(content)
    chips = re.findall(
        r'<a class="cc-chip-link" href="[^"]*"( aria-current="true")?>([^<]+)</a>', main
    )
    assert [label for _current, label in chips[:3]] == ["All", "My clubs", "This week"]
    assert chips[0][0] and not chips[1][0] and not chips[2][0]
    assert 'name="q"' in main
    assert "No upcoming events." in main
    assert "Club events are coming soon." in main
    assert 'href="/clubs/"' in main
    assert ("My events" in main) is signed_in


@pytest.mark.django_db
def test_events_tab_controls_keep_their_state(client):
    content = _main(
        client.get(reverse("events"), {"show": "week", "order": "soonest"}).content.decode()
    )
    assert '?show=week&amp;order=soonest" aria-current="true">This week</a>' in content
    assert '?show=week&amp;order=soonest" aria-current="true">Soonest first</a>' in content
    assert '?show=week&amp;order=latest">Newest first</a>' in content

    default = _main(client.get(reverse("events"), {"show": "bogus"}).content.decode())
    assert '?show=all&amp;order=latest" aria-current="true">All</a>' in default
    assert 'aria-current="true">Newest first</a>' in default


@pytest.mark.django_db
def test_events_tab_echoes_the_search_escaped_and_trimmed(client):
    content = _main(client.get(reverse("events"), {"q": "  <b>x</b>  "}).content.decode())
    assert "&lt;b&gt;x&lt;/b&gt;" in content
    assert "<b>x</b>" not in content
    assert "No events match “&lt;b&gt;x&lt;/b&gt;”." in content
    long = _main(client.get(reverse("events"), {"q": "a" * 150}).content.decode())
    assert 'value="' + "a" * 100 + '"' in long
    assert "a" * 101 not in long


@pytest.mark.django_db
def test_events_tab_my_clubs_asks_anonymous_visitors_to_sign_in(client):
    content = _main(client.get(reverse("events"), {"show": "mine"}).content.decode())
    assert "Sign in to see your clubs' events." in content
    assert 'href="/accounts/login/?next=' in content
    assert client.post(reverse("events")).status_code == 405


# --- Dormant map layer ---------------------------------------------------------


def _map_js():
    return (Path(settings.BASE_DIR) / "static" / "resources" / "map.js").read_text(encoding="utf-8")


def test_map_event_layer_is_dormant_without_event_data():
    code = _map_js()
    assert "data.events = data.events || [];" in code
    assert "if (!eventBuildings.length || hasFilter()) return;" in code
    # The building panel keeps its placeholder hint when there are no events.
    assert '["Events will appear here once club events launch."]' in code
    # Event text goes in as text nodes, never as HTML.
    event_code = code[code.index("function eventItem") : code.index("function eventItem") + 600]
    assert "html:" not in event_code


@pytest.mark.django_db
def test_map_payload_sends_no_events_yet(client):
    content = client.get(reverse("map")).content.decode()
    match = re.search(
        r'<script id="cc-map-data" type="application/json">(.*?)</script>', content, re.S
    )
    assert "events" not in json.loads(match.group(1))

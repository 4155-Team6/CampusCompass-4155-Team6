"""Phase 20k step 3: the My events page (docs/redesign/My-Events.dc.html). Clock-sensitive checks
pass a fixed ``now`` to ``my_events_context``; the view tests use offsets of days, never of hours
near midnight."""

import re
from datetime import datetime, timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from resources.clubs import add_member
from resources.models import Event, EventRegistration
from resources.my_events_page import PAST_LIMIT, my_events_context
from resources.test_phase7_events_ui import _approved_club, _event, _student

pytestmark = pytest.mark.django_db
Status = EventRegistration.Status


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def club():
    return _approved_club("Chess Club")


@pytest.fixture
def me(client):
    user = _student("me")
    client.force_login(user)
    return user


def reg(user, event, status=Status.REGISTERED, **extra):
    return EventRegistration.objects.create(user=user, event=event, status=status, **extra)


def titles(context, tab=None):
    if (tab or context["tab"]) == "past":
        return [row.event.title for row in context["past_rows"]]
    return [row.event.title for group in context["groups"] for row in group["rows"]]


def page(client, **params):
    response = client.get(reverse("my_events"), params)
    assert response.status_code == 200
    return response.content.decode()


def local(day, hour=12, month=3, year=2031):
    return timezone.make_aware(datetime(year, month, day, hour))


def fixed_event(club, host, title, day, hour=12, **extra):
    start = local(day, hour)
    return _event(
        club, host, title=title, start_time=start, end_time=start + timedelta(hours=1), **extra
    )


NOW = local(10, 8)  # Monday 2031-03-10, 8 AM


# ---- tabs -----------------------------------------------------------------------------------


def test_each_tab_lists_what_it_should(club):
    c, host = club
    user = _student("me")
    reg(user, fixed_event(c, host, "Going", 12))
    reg(user, fixed_event(c, host, "Queued", 12, hour=14), Status.WAITLISTED, waitlist_position=2)
    reg(user, fixed_event(c, host, "Invited to", 13), Status.INVITED)
    reg(user, fixed_event(c, host, "Done", 3), Status.COMPLETED)
    fixed_event(c, user, "Mine to host", 20)
    fixed_event(c, user, "Hosted before", 2)
    upcoming = my_events_context(user, "upcoming", now=NOW)
    assert sorted(titles(upcoming)) == ["Going", "Invited to", "Mine to host", "Queued"]
    assert titles(my_events_context(user, "hosting", now=NOW)) == ["Mine to host"]
    assert titles(my_events_context(user, "waitlist", now=NOW)) == ["Queued"]
    assert titles(my_events_context(user, "past", now=NOW)) == ["Done", "Hosted before"]
    assert upcoming["counts"] == {"upcoming": 4, "hosting": 1, "waitlist": 1}


def test_an_unknown_tab_falls_back_to_upcoming(me):
    assert my_events_context(me, "nonsense", now=NOW)["tab"] == "upcoming"


def test_a_host_who_also_registered_gets_one_hosting_row(club):
    c, _ = club
    user = _student("me")
    event = fixed_event(c, user, "Both", 12)
    reg(user, event)
    context = my_events_context(user, "upcoming", now=NOW)
    rows = [row for group in context["groups"] for row in group["rows"]]
    assert [(row.event.title, row.kind) for row in rows] == [("Both", "hosting")]


def test_cancelled_archived_and_other_peoples_events_are_not_listed(club):
    c, host = club
    user, other = _student("me"), _student("other")
    reg(user, fixed_event(c, host, "Cancelled", 12, status=Event.Status.CANCELLED))
    reg(user, fixed_event(c, host, "Archived", 13, status=Event.Status.ARCHIVED))
    reg(user, fixed_event(c, host, "Cancelled signup", 14), Status.CANCELLED)
    reg(user, fixed_event(c, host, "Removed", 15), Status.REMOVED_BY_OFFICER)
    reg(other, fixed_event(c, host, "Theirs", 16))
    fixed_event(c, other, "Hosted by them", 17)
    for tab in ("upcoming", "past"):
        assert titles(my_events_context(user, tab, now=NOW)) == []
    assert my_events_context(user, "upcoming", now=NOW)["is_new"] is True


def test_an_ended_invite_or_waitlist_spot_is_in_no_tab(club):
    c, host = club
    user = _student("me")
    reg(user, fixed_event(c, host, "Missed invite", 2), Status.INVITED)
    reg(user, fixed_event(c, host, "Never got in", 3), Status.WAITLISTED, waitlist_position=1)
    for tab in ("upcoming", "past", "waitlist", "hosting"):
        assert titles(my_events_context(user, tab, now=NOW)) == []


def test_hosted_cancelled_and_archived_events_are_not_listed(club):
    c, _ = club
    user = _student("me")
    fixed_event(c, user, "Called off", 12, status=Event.Status.CANCELLED)
    fixed_event(c, user, "Put away", 13, status=Event.Status.ARCHIVED)
    fixed_event(c, user, "Called off before", 2, status=Event.Status.CANCELLED)
    for tab in ("upcoming", "hosting", "past"):
        assert titles(my_events_context(user, tab, now=NOW)) == []


def test_past_is_newest_first_and_capped(club):
    c, host = club
    user = _student("me")
    for number in range(PAST_LIMIT + 5):
        start = local(1) - timedelta(days=number + 1)
        event = _event(
            c, host, title=f"Old {number}", start_time=start, end_time=start + timedelta(hours=1)
        )
        reg(user, event, Status.COMPLETED)
    past = my_events_context(user, "past", now=NOW)["past_rows"]
    assert len(past) == PAST_LIMIT and past[0].event.title == "Old 0"


# ---- grouping -------------------------------------------------------------------------------


def test_rows_are_grouped_today_this_week_and_later(club):
    c, host = club
    user = _student("me")
    for title, day in (("A", 10), ("B", 12), ("C", 16), ("D", 17), ("E", 30)):
        reg(user, fixed_event(c, host, title, day, hour=18))
    groups = my_events_context(user, "upcoming", now=NOW)["groups"]
    assert [(g["label"], [r.event.title for r in g["rows"]]) for g in groups] == [
        ("Today", ["A"]),
        ("This week", ["B", "C"]),
        ("Later", ["D", "E"]),
    ]


def test_empty_groups_are_left_out(club):
    c, host = club
    user = _student("me")
    reg(user, fixed_event(c, host, "Far", 28))
    assert [g["label"] for g in my_events_context(user, "upcoming", now=NOW)["groups"]] == ["Later"]


# ---- month grid -----------------------------------------------------------------------------


def test_the_month_grid_marks_today_and_the_days_with_something_on(club):
    c, host = club
    user = _student("me")
    reg(user, fixed_event(c, host, "Going", 12))
    reg(user, fixed_event(c, host, "Only invited", 14), Status.INVITED)
    fixed_event(c, user, "Hosting", 20)
    context = my_events_context(user, "upcoming", now=NOW)
    cells = {c["day"]: c for week in context["month_grid"] for c in week if not c["other"]}
    assert cells[10]["today"] and not cells[11]["today"]
    assert [d for d, cell in cells.items() if cell["busy"]] == [12, 20]
    assert context["month_label"] == "March"
    assert all(len(week) == 7 for week in context["month_grid"])
    assert context["month_grid"][0][0]["other"] is True  # 2031-03-01 is a Saturday, so Monday-first


# ---- the page -------------------------------------------------------------------------------


def test_the_page_requires_sign_in(client):
    response = client.get(reverse("my_events"))
    assert response.status_code == 302 and response.url.startswith(reverse("login"))


def test_a_new_account_gets_the_first_time_empty_state(client, me):
    html = page(client)
    assert (
        "You haven&#x27;t registered for anything yet" in html or "You haven't registered" in html
    )
    assert f'href="{reverse("events")}">Browse events' in html
    assert f'href="{reverse("study")}">Find a study group' in html


def test_each_empty_tab_says_what_to_do(client, me, club):
    c, host = club
    reg(me, _event(c, host, title="Going"))
    assert "You aren't hosting anything coming up" in page(client, tab="hosting")
    assert "on any waitlists" in page(client, tab="waitlist")
    assert "No past events yet." in page(client, tab="past")
    assert "registered for anything yet" not in page(client, tab="waitlist")


def test_every_row_has_its_one_action_and_pill(client, me, club):
    c, host = club
    going = _event(c, host, title="Going", hours_from_now=48)
    queued = _event(c, host, title="Queued", hours_from_now=72)
    invited = _event(c, host, title="Invited to", hours_from_now=96)
    hosted = _event(c, me, title="My own", hours_from_now=120, members_only=True)
    reg(me, going)
    reg(me, queued, Status.WAITLISTED, waitlist_position=3)
    reg(me, invited, Status.INVITED)
    html = page(client)
    assert (
        f'action="{reverse("event_unregister", args=[going.pk])}"' in html
        and ">Registered<" in html
    )
    assert (
        f'action="{reverse("event_unregister", args=[queued.pk])}"' in html
        and "Waitlist #3" in html
    )
    assert (
        f'action="{reverse("event_invite_accept", args=[invited.pk])}"' in html
        and ">Invited<" in html
    )
    assert f'href="{reverse("event_detail", args=[hosted.pk])}" aria-label="Manage My own"' in html
    assert ">Hosting<" in html and "Members only" in html


def test_past_rows_have_no_action_buttons(client, me, club):
    c, host = club
    start = timezone.now() - timedelta(days=3)
    event = _event(c, host, title="Old news", start_time=start, end_time=start + timedelta(hours=1))
    reg(me, event, Status.COMPLETED)
    hosted = _event(
        c, me, title="Hosted ago", start_time=start, end_time=start + timedelta(hours=1)
    )
    html = page(client, tab="past")
    assert "Old news" in html and "Completed" in html and "Hosted ago" in html
    assert reverse("event_unregister", args=[event.pk]) not in html
    assert f'aria-label="Manage {hosted.title}"' not in html


def test_tabs_are_links_with_the_current_one_marked(client, me, club):
    c, host = club
    reg(me, _event(c, host, title="Going"))
    html = page(client, tab="hosting")
    nav = html[html.index('class="cc-me-tabs"') :][:900]
    assert nav.count('aria-current="page"') == 1
    assert re.search(r'href="\?tab=hosting" aria-current="page"', nav)
    assert 'href="?tab=past"' in nav and 'href="?tab=waitlist"' in nav


def test_post_event_and_the_clubs_i_can_post_for_card(client, me):
    html = page(client)
    assert f'href="{reverse("event_create_pick")}"' in html
    assert "You can post events once a club gives you a role" in html
    for name, role in (("Alpha", "President"), ("Beta", "Officer"), ("Gamma", "Vice President")):
        c, president = _approved_club(name)
        add_member(actor=president, club=c, user=me, role=c.roles.get(title=role))
    html = page(client)
    card = html[html.index("Clubs I can post for") :][:1500]
    assert "Alpha" in card and "Beta" in card and "Gamma" not in card
    assert "See all 3 clubs" in card


def test_the_profile_tab_is_the_current_one_on_this_page(client, me):
    html = page(client)
    nav = html[html.index('class="cc-nav"') :][:4000]
    assert len(re.findall(r'href="/profile/"[^>]*aria-current="page"', nav)) == 2  # wide and phone


def test_the_query_count_does_not_grow_with_the_number_of_events(client, me, club):
    c, host = club

    def count():
        with CaptureQueriesContext(connection) as queries:
            page(client)
        return len(queries)

    for number in range(2):
        reg(me, _event(c, host, title=f"E{number}", hours_from_now=30 + number))
    few = count()
    for number in range(2, 14):
        event = _event(c, host, title=f"E{number}", hours_from_now=30 + number)
        reg(me, event, Status.WAITLISTED if number % 2 else Status.REGISTERED, waitlist_position=1)
        _event(c, me, title=f"H{number}", hours_from_now=60 + number)
    assert count() == few

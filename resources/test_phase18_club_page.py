"""Phase 18 task 8 (Group B): the club page (resources/templates/resources/
club_detail.html, resources/club_page.py, Group D's views.club_detail through
_club_page_context). One test per Phase A acceptance item in
docs/pipeline/group-b/19-phase18-tasks-8-10-plan.md."""

import itertools
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from resources.announcements import post_announcement
from resources.club_page import header_meta, logo_letter
from resources.clubs import register_club, seed_default_roles
from resources.models import (
    Club,
    ClubAnnouncement,
    ClubMembership,
    Event,
    EventRegistration,
)

pytestmark = pytest.mark.django_db
User = get_user_model()
_counter = itertools.count(1)


@pytest.fixture(autouse=True)
def plain_static_files(settings):
    """Render pages without needing a collected staticfiles manifest."""
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def make_club(name=None, status=Club.Status.APPROVED, **fields):
    """A club with the default roles and one person in each standing.

    Returns ``(club, people)``. ``people`` has president, vice, officer,
    treasurer, member (all active), requester, removed, outsider and staff (the
    last two with no membership). No passwords: tests sign in with force_login.
    """
    club = Club.objects.create(name=name or f"Club {next(_counter)}", status=status, **fields)
    seed_default_roles(club)
    active = ClubMembership.Status.ACTIVE
    people = {}
    for key, rank, member_status in (
        ("president", 1, active),
        ("vice", 2, active),
        ("officer", 3, active),
        ("treasurer", 4, active),
        ("member", 5, active),
        ("requester", None, ClubMembership.Status.REQUESTED),
        ("removed", None, ClubMembership.Status.REMOVED),
    ):
        user = User.objects.create_user(
            username=f"{key}-{club.pk}", first_name=f"{key.title()}name"
        )
        ClubMembership.objects.create(
            user=user,
            club=club,
            role=club.roles.get(rank=rank) if rank else None,
            status=member_status,
        )
        people[key] = user
    people["outsider"] = User.objects.create_user(username=f"outsider-{club.pk}")
    people["staff"] = User.objects.create_user(username=f"staff-{club.pk}", is_staff=True)
    return club, people


def make_event(club, start_in=timedelta(days=1), **fields):
    start = timezone.now() + start_in
    return Event.objects.create(
        club=club,
        title=fields.pop("title", f"Event {next(_counter)}"),
        start_time=start,
        end_time=fields.pop("end_time", start + timedelta(hours=2)),
        **fields,
    )


def register(event, count, status=EventRegistration.Status.REGISTERED):
    for _ in range(count):
        user = User.objects.create_user(username=f"attendee-{next(_counter)}")
        EventRegistration.objects.create(user=user, event=event, status=status)


def page(client, club, viewer=None):
    if viewer is not None:
        client.force_login(viewer)
    return client.get(reverse("club_detail", args=[club.pk])).content.decode()


def main(content):
    return content[content.index("<main>") : content.index("</main>")]


def panel(content, panel_id):
    """One tab panel's markup, from its id to the first </section> after it."""
    rest = content[content.index(f'id="{panel_id}"') :]
    return rest[: rest.index("</section>")]


def rows(html):
    return html.count('class="cc-event-row cc-club-event"')


# --- status codes -------------------------------------------------------------------


@pytest.mark.parametrize("viewer", [None, "outsider", "member", "officer"])
def test_an_approved_club_page_opens_for_everyone(client, viewer):
    club, people = make_club()
    if viewer:
        client.force_login(people[viewer])
    assert client.get(reverse("club_detail", args=[club.pk])).status_code == 200


def test_a_pending_club_is_visible_only_to_its_submitter_and_read_only(client):
    submitter = User.objects.create_user(username="founder")
    club = register_club(user=submitter, name="Pending Club")
    url = reverse("club_detail", args=[club.pk])
    assert client.get(url).status_code == 404
    client.force_login(User.objects.create_user(username="someone"))
    assert client.get(url).status_code == 404
    client.force_login(User.objects.create_user(username="admin", is_staff=True))
    assert client.get(url).status_code == 404

    client.force_login(submitter)
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    assert "Waiting for approval" in content
    assert reverse("club_join", args=[club.pk]) not in content
    assert 'id="manage"' not in content
    assert 'href="#manage"' not in content


def test_a_rejected_club_is_404_even_for_its_submitter(client):
    submitter = User.objects.create_user(username="founder")
    club = register_club(user=submitter, name="Rejected Club")
    club.status = Club.Status.REJECTED
    club.rejection_reason = "Duplicate"
    club.save()
    client.force_login(submitter)
    assert client.get(reverse("club_detail", args=[club.pk])).status_code == 404


# --- structure and header -----------------------------------------------------------


def test_the_page_has_header_tabs_sidebar_then_the_panels_in_order(client):
    club, people = make_club()
    content = page(client, club, people["president"])
    marks = [
        'class="cc-club-head"',
        'aria-label="Club sections"',
        'class="cc-club-aside"',
        'id="overview"',
        'id="events"',
        'id="members"',
        'id="announcements"',
        'id="manage"',
    ]
    positions = [content.index(mark) for mark in marks]
    assert positions == sorted(positions)


def test_the_header_shows_the_letter_category_name_and_meta_line(client):
    club, _ = make_club(
        name="(robotics) Lab", category="academic", meeting_info="Thursdays 6pm, Woodward 130"
    )
    content = page(client, club)
    head = content[content.index('class="cc-club-head"') : content.index("</header>")]
    assert '<span class="cc-club-logo" aria-hidden="true">R</span>' in head
    assert "Academic" in head
    assert "<h1>(robotics) Lab</h1>" in head
    assert "5 members · Thursdays 6pm, Woodward 130" in head


def test_the_meta_line_is_just_the_count_without_meeting_info(client):
    club, _ = make_club(meeting_info="")
    head = page(client, club).split('class="cc-club-head"')[1].split("</header>")[0]
    assert '<p class="cc-club-meta">5 members</p>' in head


def test_logo_letter_and_header_meta_helpers():
    assert logo_letter(Club(name="  3D printers")) == "3"
    assert logo_letter(Club(name="élan")) == "É"
    assert logo_letter(Club(name="!!!")) == "?"
    assert header_meta(Club(meeting_info=""), 1) == "1 member"
    assert header_meta(Club(meeting_info=" Fri "), 2) == "2 members · Fri"


def test_the_header_action_follows_the_viewers_standing(client):
    club, people = make_club()
    url = reverse("club_detail", args=[club.pk])

    head = page(client, club).split("</header>")[0]
    assert f'href="/accounts/login/?next={url}"' in head and "Sign in to join" in head

    head = page(client, club, people["outsider"]).split("</header>")[0]
    assert '<button type="submit" class="cc-button">Request to join</button>' in head

    head = page(client, club, people["requester"]).split("</header>")[0]
    assert "Join request pending" in head
    assert (
        '<button type="submit" class="cc-button cc-button--quiet">Withdraw request</button>' in head
    )

    head = page(client, club, people["officer"]).split("</header>")[0]
    assert "You're Officer" in head
    menu = head[head.index('<details class="cc-club-menu">') :]
    assert f'href="{reverse("club_leave_confirm", args=[club.pk])}"' in menu
    assert "Membership options" in menu


# --- tabs ---------------------------------------------------------------------------


def tabs(content):
    start = content.index('aria-label="Club sections"')
    return content[start : content.index("</nav>", start)]


def test_the_tab_counts(client):
    club, people = make_club()
    make_event(club)
    make_event(club, timedelta(days=2))
    make_event(club, timedelta(days=3), status=Event.Status.CANCELLED)
    make_event(club, timedelta(days=4), members_only=True)
    post_announcement(actor=people["president"], club=club, title="Fresh", audience="public")
    old = post_announcement(actor=people["president"], club=club, title="Old", audience="public")
    ClubAnnouncement.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=8))

    bar = tabs(page(client, club))  # signed out: the members-only event is not visible
    assert 'Events <span class="cc-pill cc-pill--mute">2</span>' in bar
    assert 'Members <span class="cc-pill cc-pill--mute">5</span>' in bar
    assert "cc-count--warn" not in bar  # announcements are for members: no badge for a visitor

    bar = tabs(page(client, club, people["member"]))
    assert 'Events <span class="cc-pill cc-pill--mute">3</span>' in bar
    assert (
        '<span class="cc-count cc-count--warn">1<span class="cc-visually-hidden"> new</span>' in bar
    )


def test_no_badges_when_there_is_nothing_to_count(client):
    club, _ = make_club()
    bar = tabs(page(client, club))
    assert "cc-count--warn" not in bar
    assert ">Events</a>" in bar


@pytest.mark.parametrize(
    "viewer, has_manage",
    [
        ("president", True),
        ("vice", True),
        ("officer", True),
        ("treasurer", True),
        ("member", False),
    ],
)
def test_the_manage_tab_shows_only_to_leaders(client, viewer, has_manage):
    club, people = make_club()
    assert ('href="#manage"' in tabs(page(client, club, people[viewer]))) is has_manage


# --- overview -----------------------------------------------------------------------


def test_overview_shows_the_pinned_announcement(client):
    club, people = make_club()
    post_announcement(
        actor=people["president"], club=club, title="Build week", pinned=True, audience="public"
    )
    assert "Pinned announcement" not in panel(page(client, club), "overview")  # members only
    overview = panel(page(client, club, people["member"]), "overview")
    assert "Pinned announcement" in overview
    assert "Build week" in overview


def test_overview_without_pins_or_events(client):
    club, people = make_club()
    post_announcement(actor=people["president"], club=club, title="Plain", audience="public")
    overview = panel(page(client, club, people["member"]), "overview")
    assert "Pinned announcement" not in overview
    assert "No upcoming events" in overview
    assert "No description yet." in overview


def test_overview_lists_three_events_and_the_events_tab_all_of_them(client):
    club, _ = make_club(description="We build robots.\nBeginners welcome.")
    for day in range(1, 6):
        make_event(club, timedelta(days=day))
    content = page(client, club)
    assert rows(panel(content, "overview")) == 3
    assert rows(panel(content, "events")) == 5
    assert "We build robots.<br>Beginners welcome." in panel(content, "overview")


# --- event row states ---------------------------------------------------------------


@pytest.mark.parametrize(
    "case",
    ["register", "waitlist", "full", "cancelled", "past", "registered"],
)
def test_each_event_row_state(client, case):
    club, people = make_club()
    viewer = people["member"]
    if case == "register":
        event = make_event(club, capacity=30, title="Build night")
        register(event, 14)
    elif case in ("waitlist", "full"):
        event = make_event(club, capacity=2, waitlist_cap=3 if case == "waitlist" else 0)
        register(event, 2)
    elif case == "cancelled":
        event = make_event(club, title="Called off", status=Event.Status.CANCELLED)
    elif case == "past":
        event = make_event(
            club, -timedelta(days=2), title="Last week", end_time=timezone.now() - timedelta(days=1)
        )
    else:
        event = make_event(club, capacity=10)
        EventRegistration.objects.create(user=viewer, event=event)

    events = panel(page(client, club, viewer), "events")
    register_url = reverse("event_register", args=[event.pk])
    if case == "register":
        assert f'<form method="post" action="{register_url}"' in events
        assert '<button type="submit" class="cc-button">Register</button>' in events
        assert "16 spots left" in events
    elif case == "waitlist":
        assert f'action="{register_url}"' in events
        assert "Join waitlist" in events
    elif case == "full":
        assert "Full" in events
        assert "<form" not in events
    elif case == "cancelled":
        assert (
            f'<s><a href="{reverse("event_detail", args=[event.pk])}">Called off</a></s>' in events
        )
        assert '<span class="cc-pill cc-pill--warn">Cancelled</span>' in events
        assert "<form" not in events
    elif case == "past":
        past = events[events.index("Past events") :]
        assert "Last week" in past
        assert "No upcoming events" in events
        assert "<form" not in events
    else:
        assert "Registered" in events
        assert "<form" not in events


def test_signed_out_visitors_get_sign_in_links_not_forms(client):
    club, _ = make_club()
    make_event(club, capacity=30)
    full = make_event(club, capacity=1, waitlist_cap=2)
    register(full, 1)
    content = page(client, club)
    assert "<form" not in main(content)
    url = reverse("club_detail", args=[club.pk])
    assert f'<a class="cc-button" href="/accounts/login/?next={url}">Register</a>' in content
    assert "Join waitlist" in content


def test_members_only_events_are_listed_only_for_members(client):
    club, people = make_club()
    make_event(club, title="Members night", members_only=True)
    assert "Members night" not in page(client, club)
    assert "Members night" not in page(client, club, people["outsider"])
    assert "Members night" in page(client, club, people["member"])


# --- sidebar ------------------------------------------------------------------------


def test_quick_facts(client):
    club, _ = make_club(
        category="arts", meeting_info="Fridays 5pm", contact_email="club@example.edu"
    )
    aside = page(client, club).split('class="cc-club-aside"')[1].split("</aside>")[0]
    assert "<dt>Category</dt><dd>Arts</dd>" in aside
    assert "<dt>Meets</dt><dd>Fridays 5pm</dd>" in aside
    assert '<a href="mailto:club@example.edu">club@example.edu</a>' in aside
    assert "<dt>Members</dt><dd>5</dd>" in aside

    bare, _ = make_club()
    aside = page(client, bare).split('class="cc-club-aside"')[1].split("</aside>")[0]
    assert aside.count("Not listed") == 2
    assert "mailto:" not in aside


@pytest.mark.parametrize("viewer", [None, "outsider", "requester", "member"])
def test_officers_are_public_and_member_names_are_for_members(client, viewer):
    club, people = make_club()
    content = page(client, club, people[viewer] if viewer else None)
    aside = content.split('class="cc-club-aside"')[1].split("</aside>")[0]
    for name in ("Presidentname", "Vicename", "Officername", "Treasurername"):
        assert name in aside
    if viewer == "member":
        assert "Only members can see who is in the club." not in aside
        assert 'href="#members"' in aside
        assert "+ 2 more" in aside
    else:
        assert "Membername" not in content
        assert people["member"].username not in content
        assert "Only members can see who is in the club." in aside
        assert f"/clubs/{club.pk}/members/" not in main(content)


def test_remove_buttons_appear_only_inside_manage(client):
    club, people = make_club()
    content = main(page(client, club, people["president"]))
    manage = panel(content, "manage")
    assert content.count(">Remove</button>") == manage.count(">Remove</button>") > 0
    assert ">Remove</button>" not in panel(content, "members")


def test_the_clubs_nav_item_is_current_on_a_club_page(client):
    club, _ = make_club()
    content = page(client, club)
    for css_class in ("cc-nav", "cc-tabbar"):
        start = content.index(f'<nav class="{css_class}"')
        nav = content[start : content.index("</nav>", start)]
        assert '<a class="cc-tab" href="/clubs/" aria-current="page">' in nav


def test_the_query_count_does_not_grow_with_events(client):
    club, people = make_club()
    client.force_login(people["member"])
    url = reverse("club_detail", args=[club.pk])

    def queries():
        with CaptureQueriesContext(connection) as captured:
            assert client.get(url).status_code == 200
        return len(captured)

    for day in range(1, 4):
        register(make_event(club, timedelta(days=day), capacity=20), 2)
    three = queries()
    for day in range(4, 11):
        register(make_event(club, timedelta(days=day), capacity=20), 2)
    assert queries() == three

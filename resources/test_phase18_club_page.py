"""Phase 18 task 8: the club page (resources.views.club_detail with Group B's
resources.club_pages.club_page_extras, templates/resources/club_detail.html,
_club_event_row.html and static/club_detail.js): header strip, tabs, sidebar,
event buttons, the Announcements badge and who sees what."""

import itertools
import re
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from resources.club_pages import club_page_extras
from resources.clubs import seed_default_roles
from resources.models import (
    Club,
    ClubAnnouncement,
    ClubMembership,
    Event,
    EventRegistration,
    NotificationState,
)

User = get_user_model()
_counter = itertools.count(1)
NOW = timezone.now().replace(microsecond=0)

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def plain_static_files(settings):
    """Render pages without needing a collected staticfiles manifest."""
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def make_club(**fields):
    club = Club.objects.create(
        name=fields.pop("name", "Robotics Club"), status=Club.Status.APPROVED, **fields
    )
    seed_default_roles(club)
    return club


def person(first_name=None):
    n = next(_counter)
    return User.objects.create_user(username=f"user{n}", first_name=first_name or f"Name{n}")


def join(club, user, rank=5):
    ClubMembership.objects.create(
        user=user, club=club, role=club.roles.get(rank=rank), status=ClubMembership.Status.ACTIVE
    )
    return user


def make_event(club, start_in=timedelta(days=1), **fields):
    start = NOW + start_in
    return Event.objects.create(
        club=club,
        title=fields.pop("title", f"Event {next(_counter)}"),
        start_time=start,
        end_time=start + timedelta(hours=2),
        **fields,
    )


def fill(event, count, status=EventRegistration.Status.REGISTERED):
    for _ in range(count):
        EventRegistration.objects.create(user=person(), event=event, status=status)


def page(client, club):
    return client.get(reverse("club_detail", args=[club.pk])).content.decode()


def row(html, title):
    """The markup of the first event row whose link text is ``title``."""
    start = html.rindex('<li class="cc-club-event', 0, html.index(f">{title}</a>"))
    return html[start : html.index("</li>", start)]


def panel(html, panel_id):
    start = html.index(f'<section id="{panel_id}"')
    return html[start : html.index("</section>", start)]


# --- header and tabs ----------------------------------------------------------


def test_header_shows_logo_letter_category_name_members_and_meeting(client):
    club = make_club(category="academic", meeting_info="Thursdays 6:00 PM, Woodward 130")
    join(club, person(), rank=1)
    join(club, person())
    html = page(client, club)
    head = html[html.index('<header class="cc-club-head">') :]
    head = head[: head.index("</header>")]
    assert '<span class="cc-club-logo" aria-hidden="true">R</span>' in head
    assert "Academic" in head
    assert "<h1>Robotics Club</h1>" in head
    assert "2 members · Thursdays 6:00 PM, Woodward 130" in head


def test_tabs_are_hash_links_with_counts_and_every_panel_is_rendered(client):
    club = make_club()
    join(club, person(), rank=1)
    make_event(club)
    make_event(club, timedelta(days=2))
    html = page(client, club)
    tabs = html[html.index("data-club-tabs") : html.index("</nav>", html.index("data-club-tabs"))]
    assert re.search(
        r'href="#events"[^>]*>Events <span class="cc-pill cc-pill--mute">2</span>', tabs
    )
    assert re.search(
        r'href="#members"[^>]*>Members <span class="cc-pill cc-pill--mute">1</span>', tabs
    )
    assert 'href="#overview"' in tabs and 'href="#announcements"' in tabs
    assert '<span class="cc-subtab-short">News</span>' in tabs  # the phone label
    for panel_id in ("overview", "events", "members", "announcements"):
        assert f'<section id="{panel_id}" class="cc-club-panel"' in html
    assert "club_detail.js" in html


@pytest.mark.parametrize("rank, sees_manage", [(1, True), (2, True), (3, True), (5, False)])
def test_manage_tab_shows_only_to_a_role_with_a_management_flag(client, rank, sees_manage):
    club = make_club()
    viewer = join(club, person(), rank=rank)
    client.force_login(viewer)
    html = page(client, club)
    assert ('href="#manage"' in html) is sees_manage
    assert ('id="manage"' in html) is sees_manage


def test_signed_out_visitors_get_no_manage_tab_and_no_forms(client):
    club = make_club()
    join(club, person(), rank=1)
    make_event(club, title="Build night")
    html = page(client, club)
    main = html[html.index("<main>") : html.index("</main>")]
    assert 'href="#manage"' not in html
    assert "<form" not in main
    assert "Sign in to register" in row(html, "Build night")


# --- sidebar ------------------------------------------------------------------


def test_sidebar_has_quick_facts_with_a_mailto_contact_and_public_officers(client):
    club = make_club(contact_email="robotics@example.edu", meeting_info="Thursdays")
    join(club, person("Dana"), rank=1)
    join(club, person("Plain"))
    html = page(client, club)
    aside = html[html.index("data-club-info") : html.index('<div class="cc-club-panels">')]
    assert "Club info" in aside
    assert 'href="mailto:robotics@example.edu"' in aside
    assert "Dana" in aside and "President" in aside
    assert "Plain" not in html  # a plain member is not public
    assert "Members can see who else is in the club." in aside


def test_member_preview_shows_three_names_and_how_many_more(client):
    club = make_club()
    viewer = join(club, person("Viewer"), rank=1)
    for _ in range(4):
        join(club, person())
    client.force_login(viewer)
    html = page(client, club)
    aside = html[html.index("data-club-info") : html.index('<div class="cc-club-panels">')]
    names = aside[aside.index('<ul class="cc-club-names">') :]
    names = names[: names.index("</ul>")]
    assert names.count("<li>") == 3
    assert "+ 2 more" in names
    assert 'href="#members" data-club-tab-link' in aside


# --- overview and events ------------------------------------------------------


def test_overview_shows_the_pinned_announcement_events_and_about(client):
    club = make_club(description="We build robots.")
    president = join(club, person(), rank=1)
    ClubAnnouncement.objects.create(
        club=club, author=president, title="Build week", pinned=True, audience="public"
    )
    for days in (1, 2, 3, 4):
        make_event(club, timedelta(days=days), title=f"Meeting {days}")
    overview = panel(page(client, club), "overview")
    assert "Pinned announcement" in overview and "Build week" in overview
    assert "We build robots." in overview
    assert "Meeting 3" in overview and "Meeting 4" not in overview  # at most three
    assert 'href="#events" data-club-tab-link' in overview


def test_a_club_with_no_events_says_so(client):
    club = make_club()
    assert "No upcoming events" in panel(page(client, club), "overview")


def test_event_buttons_follow_capacity_waitlist_and_the_viewers_own_registration(client):
    club = make_club()
    viewer = join(club, person())
    open_event = make_event(club, title="Open")
    make_event(club, timedelta(days=2), title="Unlimited")
    waitlist = make_event(club, timedelta(days=3), title="Waitlist", capacity=1, waitlist_cap=2)
    fill(waitlist, 1)
    full = make_event(club, timedelta(days=4), title="Full", capacity=1, waitlist_cap=1)
    fill(full, 1)
    fill(full, 1, EventRegistration.Status.WAITLISTED)
    mine = make_event(club, timedelta(days=5), title="Mine", capacity=5)
    EventRegistration.objects.create(user=viewer, event=mine)
    client.force_login(viewer)
    events = panel(page(client, club), "events")

    open_row = row(events, "Open")
    assert f'action="{reverse("event_register", args=[open_event.pk])}"' in open_row
    assert ">Register<" in open_row
    assert "Open to everyone" in row(events, "Unlimited")
    assert ">Join waitlist<" in row(events, "Waitlist")
    assert "Full, waitlist open" in row(events, "Waitlist")
    assert "<form" not in row(events, "Full") and ">Full</span>" in row(events, "Full")
    assert "<form" not in row(events, "Mine") and ">Registered</span>" in row(events, "Mine")
    assert "4 spots left" in row(events, "Mine")


def test_cancelled_and_past_events_have_no_button(client):
    club = make_club()
    viewer = join(club, person())
    make_event(club, title="Called off", status=Event.Status.CANCELLED)
    make_event(club, -timedelta(days=2), title="Last week")
    client.force_login(viewer)
    events = panel(page(client, club), "events")
    cancelled = row(events, "Called off")
    assert "cc-club-event--cancelled" in cancelled
    assert ">Cancelled</span>" in cancelled and "<form" not in cancelled
    assert "Past events" in events
    past = row(events, "Last week")
    assert "<form" not in past and "cc-button" not in past
    # Neither counts as upcoming on the Events tab.
    assert 'href="#events" id="tab-events">Events</a>' in page(client, club)


def test_members_only_events_stay_hidden_from_non_members(client):
    club = make_club()
    make_event(club, title="Members night", members_only=True)
    client.force_login(person())
    assert "Members night" not in page(client, club)


def test_register_button_posts_to_the_events_view_and_registers(client):
    club = make_club()
    viewer = join(club, person())
    event = make_event(club, capacity=10)
    client.force_login(viewer)
    response = client.post(reverse("event_register", args=[event.pk]))
    assert response.status_code == 302
    assert EventRegistration.objects.get(user=viewer, event=event).status == "registered"
    assert ">Registered</span>" in page(client, club)


# --- announcements badge --------------------------------------------------------


def test_unread_badge_counts_announcements_since_the_member_last_opened_updates(client):
    club = make_club()
    president = join(club, person(), rank=1)
    member = join(club, person())
    old = ClubAnnouncement.objects.create(club=club, author=president, title="Old")
    ClubAnnouncement.objects.filter(pk=old.pk).update(created_at=NOW - timedelta(days=2))
    NotificationState.objects.create(user=member, notifications_seen_at=NOW - timedelta(days=1))
    ClubAnnouncement.objects.create(club=club, author=president, title="New")
    client.force_login(member)
    assert '<span class="cc-tab-badge">1<span class="cc-visually-hidden"> unread</span>' in page(
        client, club
    )

    NotificationState.objects.filter(user=member).update(notifications_seen_at=timezone.now())
    assert "cc-tab-badge" not in page(client, club)


def test_no_badge_for_non_members_or_for_your_own_posts(client):
    club = make_club()
    president = join(club, person(), rank=1)
    ClubAnnouncement.objects.create(club=club, author=president, title="Hello", audience="public")
    client.force_login(president)
    assert "cc-tab-badge" not in page(client, club)
    client.force_login(person())
    assert "cc-tab-badge" not in page(client, club)


# --- cost -----------------------------------------------------------------------


def test_extras_query_count_does_not_grow_with_the_number_of_events():
    club = make_club()
    viewer = join(club, person(), rank=1)

    def queries():
        with CaptureQueriesContext(connection) as captured:
            club_page_extras(viewer, club)
        return len(captured)

    make_event(club)
    one = queries()
    for days in range(2, 9):
        make_event(club, timedelta(days=days), capacity=3)
    assert queries() == one

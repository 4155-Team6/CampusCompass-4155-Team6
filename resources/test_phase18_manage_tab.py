"""Phase 18 task 9 (Group B, built with the owner's permission on Group D's
views): the club page's Manage tab. Each section shows only when the viewer's
role has its flag (resources/club_page.py manage_flags), and every Manage
action refuses a signed-in user without the flag with a 403 before it reads or
writes anything (resources/views.py, event_views.event_cancel). Plan:
docs/pipeline/group-b/19-phase18-tasks-8-10-plan.md, sections 4 and 5.3."""

import itertools
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from resources.club_page import hidden_note, manage_flags, role_note
from resources.clubs import CANNOT_EDIT_CLUB_INFO, seed_default_roles, update_club_info
from resources.models import (
    Club,
    ClubAnnouncement,
    ClubInvite,
    ClubMembership,
    Event,
    EventRegistration,
)

pytestmark = pytest.mark.django_db
User = get_user_model()
_counter = itertools.count(1)

SECTIONS = (
    "manage-info",
    "manage-events",
    "manage-members",
    "manage-requests",
    "manage-announcements",
    "manage-danger",
)


@pytest.fixture(autouse=True)
def plain_static_files(settings):
    """Render pages without needing a collected staticfiles manifest."""
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def make_club(**fields):
    """A club with the default roles and one person in each standing: president,
    vice, officer, treasurer, member and other (plain members), requester,
    requester2, removed, plus outsider and staff with no membership."""
    club = Club.objects.create(name=f"Club {next(_counter)}", status=Club.Status.APPROVED, **fields)
    seed_default_roles(club)
    active = ClubMembership.Status.ACTIVE
    requested = ClubMembership.Status.REQUESTED
    people = {}
    for key, rank, member_status in (
        ("president", 1, active),
        ("vice", 2, active),
        ("officer", 3, active),
        ("treasurer", 4, active),
        ("member", 5, active),
        ("other", 5, active),
        ("requester", None, requested),
        ("requester2", None, requested),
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


def make_event(club, creator=None, **fields):
    start = timezone.now() + fields.pop("start_in", timedelta(days=1))
    return Event.objects.create(
        club=club,
        created_by=creator,
        title=fields.pop("title", f"Event {next(_counter)}"),
        start_time=start,
        end_time=start + timedelta(hours=2),
        **fields,
    )


def snapshot():
    """Every row a Manage action could change, to prove a refusal changed nothing."""
    return (
        list(
            Club.objects.order_by("pk").values_list(
                "pk", "name", "status", "description", "category", "contact_email", "meeting_info"
            )
        ),
        list(
            ClubMembership.objects.order_by("pk").values_list(
                "pk", "user", "club", "role", "status"
            )
        ),
        list(ClubAnnouncement.objects.order_by("pk").values_list("pk", "title")),
        list(Event.objects.order_by("pk").values_list("pk", "title", "status")),
        list(EventRegistration.objects.order_by("pk").values_list("pk", "user", "event", "status")),
    )


def page(client, club, viewer=None):
    if viewer is not None:
        client.force_login(viewer)
    return client.get(reverse("club_detail", args=[club.pk])).content.decode()


def manage_panel(content):
    """The Manage panel, up to its first </section> (it nests none)."""
    if 'id="manage"' not in content:
        return ""
    rest = content[content.index('id="manage"') :]
    return rest[: rest.index("</section>")]


def shown(content):
    return {section for section in SECTIONS if f'id="{section}"' in content}


def turn_on(club, flag):
    club.roles.filter(rank=5).update(**{flag: True})


# --- who sees which section ---------------------------------------------------------


def test_officer_sees_club_info_and_events_but_nothing_about_members(client):
    club, people = make_club()
    content = page(client, club, people["officer"])
    assert 'id="manage"' in content
    assert shown(content) == {"manage-info", "manage-events", "manage-announcements"}
    manage = manage_panel(content)
    # Remove, approve, decline and add all post under /clubs/<id>/members/.
    for name in ("club_remove_member", "club_approve_member", "club_decline_member"):
        assert reverse(name, args=[club.pk, people["other"].pk]) not in manage, name
    assert f"/clubs/{club.pk}/members/" not in manage
    assert reverse("club_invite_member", args=[club.pk]) not in manage
    assert reverse("club_transfer", args=[club.pk]) not in manage
    assert (
        "Members, join requests and the danger zone are hidden because your role does not "
        "include them." in content
    )


def test_vice_president_also_sees_members_and_join_requests(client):
    club, people = make_club()
    content = page(client, club, people["vice"])
    assert shown(content) == set(SECTIONS) - {"manage-danger"}
    assert reverse("club_transfer", args=[club.pk]) not in content


@pytest.mark.parametrize(
    "viewer, has_danger",
    [
        ("president", True),
        ("vice", False),
        ("officer", False),
        ("treasurer", False),
        ("member", False),
    ],
)
def test_only_the_president_sees_the_danger_zone(client, viewer, has_danger):
    club, people = make_club()
    content = page(client, club, people[viewer])
    assert ('id="manage-danger"' in content) is has_danger
    if has_danger:
        assert shown(content) == set(SECTIONS)
        danger = content[content.index('id="manage-danger"') :]
        danger = danger[: danger.index("</details>")]
        assert f'href="{reverse("club_transfer", args=[club.pk])}"' in danger
        assert "Archiving a club is done by a site admin." in danger


def test_treasurer_sees_only_club_info(client):
    club, people = make_club()
    content = page(client, club, people["treasurer"])
    assert 'id="manage"' in content
    assert shown(content) == {"manage-info"}


@pytest.mark.parametrize("viewer", [None, "member", "outsider", "requester", "removed", "staff"])
def test_non_leaders_see_no_manage_tab(client, viewer):
    club, people = make_club()
    content = page(client, club, people[viewer] if viewer else None)
    assert 'id="manage"' not in content
    assert 'href="#manage"' not in content
    assert shown(content) == set()


def test_the_section_nav_lists_only_shown_sections_and_highlights_the_first(client):
    club, people = make_club()
    manage = manage_panel(page(client, club, people["officer"]))
    nav = manage[manage.index('class="cc-card cc-manage-nav"') : manage.index("</nav>")]
    assert '<a href="#manage-info" aria-current="true">Club info</a>' in nav
    assert '<a href="#manage-events">Events</a>' in nav
    assert '<a href="#manage-announcements">Announcements</a>' in nav
    assert "#manage-members" not in nav and "#manage-danger" not in nav


def test_the_events_section_lists_events_with_their_registrations(client):
    club, people = make_club()
    open_event = make_event(club, title="Weekly build", capacity=30)
    full = make_event(
        club, title="Soldering", capacity=1, waitlist_cap=5, start_in=timedelta(days=2)
    )
    for event, count, status in ((open_event, 2, "registered"), (full, 1, "registered")):
        for _ in range(count):
            user = User.objects.create_user(username=f"a-{next(_counter)}")
            EventRegistration.objects.create(user=user, event=event, status=status)
    for _ in range(3):
        user = User.objects.create_user(username=f"w-{next(_counter)}")
        EventRegistration.objects.create(user=user, event=full, status="waitlisted")
    make_event(club, title="Called off", status=Event.Status.CANCELLED)

    content = page(client, club, people["officer"])
    events = content[content.index('id="manage-events"') :]
    events = events[: events.index("</details>")]
    assert f'href="{reverse("event_create_pick")}?club={club.pk}">New event</a>' in events
    assert "· 2 of 30" in events and ">Open</span>" in events
    assert "· 1 of 1" in events and "Full, 3 waiting" in events
    assert f'href="{reverse("event_edit", args=[open_event.pk])}"' in events
    assert f'action="{reverse("event_cancel", args=[full.pk])}"' in events
    assert "Called off" not in events  # cancelled events have their own tab


# --- one test per flag ---------------------------------------------------------------


def _forbidden(client, requests):
    """Send each (method, url, data) request; every one must be a 403 that changes nothing."""
    before = snapshot()
    for method, url, data in requests:
        response = getattr(client, method)(url, data or {})
        assert response.status_code == 403, (method, url)
    assert snapshot() == before


def test_can_edit_club_info_flag(client):
    club, people = make_club()
    member = people["member"]
    assert "manage-info" not in shown(page(client, club, member))
    url = reverse("club_edit_info", args=[club.pk])
    data = {"description": "Hacked", "category": "arts", "contact_email": "", "meeting_info": ""}
    _forbidden(client, [("post", url, data), ("get", url, None)])

    turn_on(club, "can_edit_club_info")
    assert shown(page(client, club, member)) == {"manage-info"}
    assert client.post(url, data).status_code == 302
    club.refresh_from_db()
    assert club.description == "Hacked"


def test_can_post_events_flag(client):
    club, people = make_club()
    member = people["member"]
    event = make_event(club, people["officer"])
    assert "manage-events" not in shown(page(client, club, member))
    create = reverse("event_create", args=[club.pk])
    _forbidden(
        client,
        [
            ("get", create, None),
            ("post", create, {"title": "Sneaky"}),
            ("get", reverse("event_edit", args=[event.pk]), None),
            ("post", reverse("event_cancel", args=[event.pk]), None),
        ],
    )

    turn_on(club, "can_post_events")
    assert shown(page(client, club, member)) == {"manage-events"}
    assert client.get(create).status_code == 200
    assert client.post(reverse("event_cancel", args=[event.pk])).status_code == 302
    event.refresh_from_db()
    assert event.status == Event.Status.CANCELLED


def test_can_manage_members_flag(client):
    club, people = make_club()
    member = people["member"]
    assert "manage-members" not in shown(page(client, club, member))
    add = reverse("club_invite_member", args=[club.pk])
    remove = reverse("club_remove_member", args=[club.pk, people["other"].pk])
    _forbidden(
        client,
        [("post", add, {"username": people["outsider"].username}), ("post", remove, None)],
    )

    turn_on(club, "can_manage_members")
    assert shown(page(client, club, member)) == {"manage-members"}
    assert client.post(add, {"username": people["outsider"].username}).status_code == 302
    assert ClubInvite.objects.filter(
        invited_user=people["outsider"], club=club, status="pending"
    ).exists()


def test_can_approve_members_flag(client):
    club, people = make_club()
    member = people["member"]
    assert "manage-requests" not in shown(page(client, club, member))
    approve = reverse("club_approve_member", args=[club.pk, people["requester"].pk])
    decline = reverse("club_decline_member", args=[club.pk, people["requester"].pk])
    _forbidden(client, [("post", approve, None), ("post", decline, None)])

    turn_on(club, "can_approve_members")
    assert shown(page(client, club, member)) == {"manage-requests"}
    assert client.post(approve).status_code == 302
    assert (
        ClubMembership.objects.get(user=people["requester"], club=club).status
        == ClubMembership.Status.ACTIVE
    )


def test_can_post_announcements_flag(client):
    club, people = make_club()
    member = people["member"]
    assert "manage-announcements" not in shown(page(client, club, member))
    url = reverse("club_announcements_manage", args=[club.pk])
    data = {"title": "Hello", "body": ""}
    _forbidden(client, [("post", url, data)])

    turn_on(club, "can_post_announcements")
    assert shown(page(client, club, member)) == {"manage-announcements"}
    assert client.post(url, data).status_code == 302
    assert ClubAnnouncement.objects.filter(club=club, title="Hello").exists()


def test_president_only_danger_zone(client):
    club, people = make_club()
    vice = people["vice"]
    assert "manage-danger" not in shown(page(client, club, vice))
    _forbidden(
        client,
        [
            ("get", reverse("club_transfer", args=[club.pk]), None),
            (
                "post",
                reverse("club_transfer_submit", args=[club.pk]),
                {"new_president": vice.pk},
            ),
        ],
    )
    assert ClubMembership.objects.get(user=people["president"], club=club).role.rank == 1
    assert ClubMembership.objects.get(user=vice, club=club).role.rank == 2


# --- club info ----------------------------------------------------------------------


def test_club_info_edit_saves_and_shows_on_the_page(client):
    club, people = make_club()
    client.force_login(people["officer"])
    response = client.post(
        reverse("club_edit_info", args=[club.pk]),
        {
            "description": "New text",
            "category": "arts",
            "contact_email": "club@example.edu",
            "meeting_info": "Fridays 5pm, Student Union 200",
        },
    )
    assert response.status_code == 302
    assert response["Location"] == f"/clubs/{club.pk}/#manage-info"
    club.refresh_from_db()
    assert (club.description, club.category, club.contact_email, club.meeting_info) == (
        "New text",
        "arts",
        "club@example.edu",
        "Fridays 5pm, Student Union 200",
    )
    content = client.get(reverse("club_detail", args=[club.pk])).content.decode()
    head = content[content.index('class="cc-club-head"') : content.index("</header>")]
    assert "Arts" in head
    assert "Fridays 5pm, Student Union 200" in head
    assert "New text" in content[content.index('id="overview"') :]
    assert "Club info saved." in content


@pytest.mark.parametrize(
    "field, value",
    [("contact_email", "not-an-email"), ("contact_email", "a@b.edu?bcc=x@y.edu"), ("category", "")],
)
def test_club_info_edit_rejects_a_bad_email_and_changes_nothing(client, field, value):
    club, people = make_club(description="Old", meeting_info="Mondays")
    client.force_login(people["officer"])
    data = {"description": "Changed", "category": "arts", "contact_email": "", "meeting_info": "X"}
    data[field] = value
    before = snapshot()
    response = client.post(reverse("club_edit_info", args=[club.pk]), data)
    assert response.status_code == 200
    content = response.content.decode()
    assert 'data-initial-tab="manage"' in content
    info = content[content.index('id="manage-info"') :]
    label = "Contact email" if field == "contact_email" else "Category"
    after_label = info[info.index(f">{label}</label>") :]
    assert 'class="errorlist' in after_label[: after_label.index("</p>")]
    assert snapshot() == before
    head = content[content.index('class="cc-club-head"') : content.index("</header>")]
    assert "Mondays" in head  # the header still shows the saved row, not the rejected edit


def test_club_info_edit_get_redirects_to_the_section(client):
    club, people = make_club()
    client.force_login(people["officer"])
    before = snapshot()
    response = client.get(reverse("club_edit_info", args=[club.pk]))
    assert response.status_code == 302
    assert response["Location"] == f"/clubs/{club.pk}/#manage-info"
    assert snapshot() == before


def test_club_info_edit_is_404_for_a_club_that_is_not_approved(client):
    club, people = make_club()
    Club.objects.filter(pk=club.pk).update(status=Club.Status.PENDING)
    client.force_login(people["officer"])
    response = client.post(reverse("club_edit_info", args=[club.pk]), {"category": "arts"})
    assert response.status_code == 404


def test_update_club_info_refuses_a_member(client):
    club, people = make_club()
    fields = {
        "description": " Text ",
        "category": "service",
        "contact_email": " a@b.edu ",
        "meeting_info": " Tue ",
    }
    before = snapshot()
    with pytest.raises(ValidationError) as error:
        update_club_info(actor=people["member"], club=club, **fields)
    assert error.value.messages == [CANNOT_EDIT_CLUB_INFO]
    assert snapshot() == before

    update_club_info(actor=people["treasurer"], club=club, **fields)
    club.refresh_from_db()
    assert (club.description, club.category, club.contact_email, club.meeting_info) == (
        "Text",
        "service",
        "a@b.edu",
        "Tue",
    )


# --- behaviour that must not change ---------------------------------------------------


def test_removing_yourself_needs_no_flag(client):
    club, people = make_club()
    member = people["member"]
    client.force_login(member)
    response = client.post(reverse("club_remove_member", args=[club.pk, member.pk]))
    assert response.status_code == 302
    assert (
        ClubMembership.objects.get(user=member, club=club).status == ClubMembership.Status.REMOVED
    )


def test_study_session_cancel_is_unchanged(client):
    host = User.objects.create_user(username="host")
    start = timezone.now() + timedelta(days=1)
    session = Event.objects.create(
        club=None,
        created_by=host,
        title="Calc review",
        start_time=start,
        end_time=start + timedelta(hours=1),
    )
    client.force_login(User.objects.create_user(username="stranger"))
    response = client.post(reverse("event_cancel", args=[session.pk]))
    assert response.status_code == 302
    session.refresh_from_db()
    assert session.status == Event.Status.ACTIVE

    client.force_login(host)
    assert client.post(reverse("event_cancel", args=[session.pk])).status_code == 302
    session.refresh_from_db()
    assert session.status == Event.Status.CANCELLED


def test_signed_out_manage_posts_still_go_to_login(client):
    club, people = make_club()
    event = make_event(club, people["officer"])
    target = people["requester"].pk
    urls = [
        reverse("club_edit_info", args=[club.pk]),
        reverse("event_create", args=[club.pk]),
        reverse("event_edit", args=[event.pk]),
        reverse("event_cancel", args=[event.pk]),
        reverse("club_invite_member", args=[club.pk]),
        reverse("club_remove_member", args=[club.pk, people["member"].pk]),
        reverse("club_approve_member", args=[club.pk, target]),
        reverse("club_decline_member", args=[club.pk, target]),
        reverse("club_announcements_manage", args=[club.pk]),
        reverse("club_transfer_submit", args=[club.pk]),
    ]
    before = snapshot()
    for url in urls:
        response = client.post(url, {"title": "x", "username": "x", "category": "arts"})
        assert response.status_code == 302, url
        assert response["Location"].startswith("/accounts/login/"), url
    assert client.get(reverse("club_transfer", args=[club.pk]))["Location"].startswith(
        "/accounts/login/"
    )
    assert snapshot() == before


def test_manage_actions_redirect_to_their_section(client):
    club, people = make_club()
    client.force_login(people["president"])
    base = f"/clubs/{club.pk}/"
    cases = [
        (
            reverse("club_approve_member", args=[club.pk, people["requester"].pk]),
            {},
            "manage-requests",
        ),
        (
            reverse("club_decline_member", args=[club.pk, people["requester2"].pk]),
            {},
            "manage-requests",
        ),
        (
            reverse("club_invite_member", args=[club.pk]),
            {"username": people["outsider"].username},
            "manage-members",
        ),
        (reverse("club_remove_member", args=[club.pk, people["other"].pk]), {}, "manage-members"),
    ]
    for url, data, section in cases:
        response = client.post(url, data)
        assert response.status_code == 302, url
        assert response["Location"] == f"{base}#{section}", url
    assert (
        ClubMembership.objects.get(user=people["other"], club=club).status
        == ClubMembership.Status.REMOVED
    )
    # Posting an announcement happens on its own Manage announcements page and returns there.
    posted = client.post(reverse("club_announcements_manage", args=[club.pk]), {"title": "Hi"})
    assert posted.status_code == 302
    assert posted["Location"] == reverse("club_announcements_manage", args=[club.pk])


# --- the role note and the hidden note ---------------------------------------------------


@pytest.mark.parametrize(
    "role, note, hidden",
    [
        (
            "president",
            "You can edit club info, post events, post announcements, approve join requests "
            "and manage members. You can also transfer the presidency.",
            None,
        ),
        (
            "vice",
            "You can edit club info, post events, post announcements, approve join requests "
            "and manage members.",
            "The danger zone is hidden because your role does not include it.",
        ),
        (
            "officer",
            "You can edit club info, post events and post announcements. Member tools need a "
            "Vice President or the President.",
            "Members, join requests and the danger zone are hidden because your role does not "
            "include them.",
        ),
        (
            "treasurer",
            "You can edit club info. Member tools need a Vice President or the President.",
            "Events, members, join requests, announcements and the danger zone are hidden "
            "because your role does not include them.",
        ),
    ],
)
def test_role_note_and_hidden_note_text(client, role, note, hidden):
    club, people = make_club()
    flags = manage_flags(people[role], club)
    assert flags["any"]
    assert role_note(flags) == note
    assert hidden_note(flags) == hidden
    content = page(client, club, people[role])
    assert note in content
    if hidden:
        assert hidden in content


def test_a_plain_member_has_no_flags():
    club, people = make_club()
    flags = manage_flags(people["member"], club)
    assert not flags["any"]
    assert role_note(flags) == ""

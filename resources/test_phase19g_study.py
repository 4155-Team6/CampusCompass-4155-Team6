"""Phase 19g A: the Study groups page as session cards (docs/redesign/Study-Groups.dc.html)."""

import re
from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from resources import study_cards
from resources.events import register_for_event, seat_outcome, session_action
from resources.friends import accept_friendship, request_friendship
from resources.models import Building, Event, EventRegistration

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def make_user(name, **extra):
    return get_user_model().objects.create_user(username=name, password="pw", **extra)


def make_building(name="Atkins Library"):
    return Building.objects.create(
        name=name,
        campus_number="0004",
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
        building_type="academic",
    )


def make_session(host, title="Calc review", *, hours=24, **overrides):
    now = timezone.now()
    fields = {
        "club": None,
        "created_by": host,
        "title": title,
        "event_type": Event.EventType.STUDY_GROUP,
        "start_time": now + timedelta(hours=hours),
        "end_time": now + timedelta(hours=hours + 2),
        "waitlist_cap": 5,
        "capacity": 3,
        "course_tag": "MATH 2164",
    }
    fields.update(overrides)
    return Event.objects.create(**fields)


def page(client, **params):
    return client.get(reverse("study"), params).content.decode()


def card(content, title):
    start = content.index(f">{title}</a>")
    begin = content.rindex('<li class="cc-ses', 0, start)
    return content[begin : content.index("</li>", start)]


@pytest.fixture
def host():
    return make_user("hosty", first_name="Hosty", last_name="McHost")


@pytest.fixture
def viewer(client):
    account = make_user("viewer")
    client.force_login(account)
    return account


# --- structure ---------------------------------------------------------------------------


def test_a_card_shows_title_course_time_place_host_and_seats(client, host, viewer):
    make_session(
        host, "Calc review", building=make_building(), location_detail="3rd floor", hours=30
    )
    html = card(page(client), "Calc review")
    assert 'class="cc-course">MATH 2164<' in html
    assert re.search(r'<a class="cc-card-link" href="/events/\d+/">Calc review</a>', html)
    assert "Atkins Library, 3rd floor" in html
    assert "0 of 3 seats taken" in html
    assert len(re.findall(r"<i[ >]", html)) == 3 and 'class="cc-seats" aria-hidden="true"' in html


def test_seat_dots_are_filled_for_taken_seats_and_the_text_says_how_many(client, host, viewer):
    session = make_session(host, capacity=5)
    for name in ("a", "b", "c"):
        register_for_event(user=make_user(name), event=session)
    html = card(page(client), "Calc review")
    assert html.count('<i class="f">') == 3 and html.count("<i></i>") == 2
    assert "3 of 5 seats taken" in html


def test_an_unlimited_session_has_no_dots_and_says_so(client, host, viewer):
    make_session(host, capacity=None)
    html = card(page(client), "Calc review")
    assert not re.search(r"<i[ >]", html) and "0 going, no seat limit" in html


def test_a_big_session_shows_the_count_in_words_not_dozens_of_dots(client, host, viewer):
    make_session(host, capacity=40)
    html = card(page(client), "Calc review")
    assert not re.search(r"<i[ >]", html) and "0 of 40 seats taken" in html


def test_a_session_starting_soon_says_when_and_a_later_one_says_the_date(client, host, viewer):
    make_session(host, "Soon one", hours=1)
    make_session(host, "Later one", hours=50)
    content = page(client)
    assert re.search(r"Starts in \d+\s*(hour|minutes?)", card(content, "Soon one"))
    assert "Starts in" not in card(content, "Later one")
    live = make_session(
        host,
        "Live one",
        start_time=timezone.now() - timedelta(minutes=10),
        end_time=timezone.now() + timedelta(hours=1),
    )
    assert "Happening now" in card(page(client), live.title)


# --- the action on each card ---------------------------------------------------------------


def test_a_session_with_room_offers_join_posting_to_the_register_route(client, host, viewer):
    session = make_session(host)
    html = card(page(client), "Calc review")
    assert f'action="{reverse("event_register", args=[session.pk])}"' in html
    assert ">Join</button>" in html and "Leave" not in html and "Join waitlist" not in html


def test_a_full_session_with_waitlist_room_offers_join_waitlist(client, host, viewer):
    session = make_session(host, capacity=1)
    register_for_event(user=make_user("seat"), event=session)
    html = card(page(client), "Calc review")
    assert (
        ">Join waitlist</button>" in html
        and f'action="{reverse("event_register", args=[session.pk])}"' in html
    )
    assert "Full: 1 of 1 seats taken" in html


def test_a_full_session_with_a_full_waitlist_says_full_with_no_button(client, host, viewer):
    session = make_session(host, capacity=1, waitlist_cap=0)
    register_for_event(user=make_user("seat"), event=session)
    html = card(page(client), "Calc review")
    assert 'class="cc-ses-note">Full<' in html and "<button" not in html


def test_a_registered_viewer_gets_leave_posting_to_unregister_and_the_in_pill(client, host, viewer):
    session = make_session(host)
    register_for_event(user=viewer, event=session)
    html = card(page(client), "Calc review")
    assert f'action="{reverse("event_unregister", args=[session.pk])}"' in html
    assert ">Leave</button>" in html and "You're in" in html and ">Join<" not in html


def test_a_waitlisted_viewer_sees_their_place_and_leave_waitlist(client, host, viewer):
    session = make_session(host, capacity=1)
    register_for_event(user=make_user("seat"), event=session)
    register_for_event(user=make_user("second"), event=session)
    register_for_event(user=viewer, event=session)
    html = card(page(client), "Calc review")
    assert "On the waitlist" in html and "You&#x27;re #2 on the waitlist" in html.replace(
        "'", "&#x27;"
    )
    assert (
        ">Leave waitlist</button>" in html
        and f'action="{reverse("event_unregister", args=[session.pk])}"' in html
    )


def test_the_host_gets_manage_and_the_hosting_pill_not_join(client, host):
    client.force_login(host)
    session = make_session(host)
    html = card(page(client), "Calc review")
    assert "You're hosting" in html and ">Manage</a>" in html
    assert f'href="{reverse("event_detail", args=[session.pk])}"' in html
    assert "<button" not in html


def test_an_invited_viewer_is_pointed_at_the_invite(client, host, viewer):
    session = make_session(host)
    EventRegistration.objects.create(user=viewer, event=session, status="invited")
    html = card(page(client), "Calc review")
    assert ">View invite</a>" in html and "<button" not in html


def test_a_viewer_removed_by_the_host_cannot_rejoin(client, host, viewer):
    session = make_session(host)
    EventRegistration.objects.create(user=viewer, event=session, status="removed_by_officer")
    html = card(page(client), "Calc review")
    assert "Removed by the host" in html and "<button" not in html


def test_a_cancelled_session_shows_cancelled_and_no_action(client, host, viewer):
    make_session(host, "Called off", status=Event.Status.CANCELLED)
    html = card(page(client), "Called off")
    assert "Cancelled" in html and "<button" not in html and "cc-ses--off" in html
    assert (
        "seats taken" not in html and "cc-seats" not in html
    )  # nothing to count on a called-off session


def test_past_sessions_stay_hidden_and_show_ended_when_asked_for(client, host, viewer):
    past = make_session(
        host,
        "Old one",
        start_time=timezone.now() - timedelta(hours=5),
        end_time=timezone.now() - timedelta(hours=3),
    )
    assert "Old one" not in page(client)
    shown = card(page(client, past="1"), past.title)
    assert "Ended" in shown and "<button" not in shown


def test_a_signed_out_visitor_sees_the_card_with_a_sign_in_link_and_no_personal_state(client, host):
    make_session(host)
    html = card(page(client), "Calc review")
    assert re.search(r'href="/accounts/login/\?next=/study/">Sign in to join</a>', html)
    assert "<button" not in html and "You're in" not in html and "You're hosting" not in html


def test_the_action_decision_is_the_registration_rule_not_a_copy():
    """seat_outcome is the rule register_for_event uses, so a button is only offered when pressing
    it would work."""
    assert seat_outcome(None, 0, 99, 0) == "registered"
    assert seat_outcome(3, 0, 2, 0) == "registered"
    assert seat_outcome(3, 2, 3, 1) == "waitlisted"
    assert seat_outcome(3, 2, 3, 2) == "full"
    assert seat_outcome(3, 0, 3, 0) == "full"


@pytest.mark.parametrize(
    "capacity,waitlist_cap,taken", [(2, 1, 0), (2, 1, 2), (1, 0, 1), (None, 0, 5)]
)
def test_a_join_button_is_shown_exactly_when_registering_would_succeed(
    client, host, viewer, capacity, waitlist_cap, taken
):
    session = make_session(host, capacity=capacity, waitlist_cap=waitlist_cap)
    for index in range(taken):
        register_for_event(user=make_user(f"p{index}"), event=session)
    html = card(page(client), "Calc review")
    offered = ">Join</button>" in html or ">Join waitlist</button>" in html
    try:
        register_for_event(user=viewer, event=session)
        works = True
    except Exception:
        works = False
    assert offered == works


def test_session_action_orders_closed_ended_host_then_registration():
    now = timezone.now()
    host_user = make_user("h")
    event = make_session(host_user)
    assert session_action(event, None, 0, 0, user_is_host=True, now=now)[0] == "host"
    cancelled = make_session(host_user, status=Event.Status.CANCELLED)
    assert session_action(cancelled, None, 0, 0, user_is_host=True, now=now)[0] == "closed"
    assert (
        session_action(event, None, 0, 0, user_is_host=False, now=now + timedelta(days=3))[0]
        == "ended"
    )
    assert (
        session_action(event, ("registered", None), 0, 0, user_is_host=False, now=now)[0] == "leave"
    )


# --- privacy: who is named -----------------------------------------------------------------------


def test_a_stranger_sees_a_student_not_the_hosts_name(client, host, viewer):
    make_session(host)
    html = card(page(client), "Calc review")
    assert "Hosted by a student" in html
    assert "Hosty" not in html and "hosty" not in html and "cc-avatar--small" not in html


def test_a_friend_sees_the_hosts_name_and_initials(client, host, viewer):
    request_friendship(requester=viewer, addressee=host)
    accept_friendship(actor=host, other=viewer)
    make_session(host)
    html = card(page(client), "Calc review")
    assert "Hosted by Hosty McHost" in html and ">HM<" in html


def test_attendee_names_never_appear(client, host, viewer):
    session = make_session(host)
    register_for_event(
        user=make_user("secret-attendee", first_name="Sally", last_name="Secret"), event=session
    )
    content = page(client)
    assert "secret-attendee" not in content and "Sally" not in content


def test_a_friends_only_session_still_hides_from_a_stranger(client, host, viewer):
    make_session(host, "Friends only chem", visibility="friends_only")
    assert "Friends only chem" not in page(client)


# --- filters, panel, empty states -----------------------------------------------------------------


def test_every_existing_filter_is_still_in_the_form_with_its_parameter(client, host, viewer):
    content = page(client)
    form = content[content.index('<form method="get" class="cc-study-filters"') :][:3500]
    for name in ("q", "course_tag", "meeting_mode", "building", "when", "open", "friends"):
        assert f'name="{name}"' in form, name
    for label_for in ("study-q", "study-course", "study-mode", "study-building", "study-when"):
        assert f'for="{label_for}"' in form and f'id="{label_for}"' in form


def test_the_filters_still_narrow_the_cards(client, host, viewer):
    make_session(host, "Calc one", course_tag="MATH 2164")
    make_session(host, "Intro two", course_tag="ITSC 4155", meeting_mode="online")
    narrowed = page(client, course_tag="ITSC 4155")
    assert "Intro two" in narrowed and "Calc one" not in narrowed


def test_friends_and_host_a_session_sit_beside_the_title_for_signed_in_students_only(client, host):
    assert 'href="/friends/"' not in page(client) and "Host a session" not in page(client)
    client.force_login(make_user("someone"))
    content = page(client)
    assert 'href="/friends/">Friends</a>' in content
    assert f'href="{reverse("session_create")}">Host a session</a>' in content


def test_the_phone_switch_is_still_there(client):
    content = page(client)
    assert '<nav class="cc-switch" aria-label="Events and study groups">' in content
    assert re.search(r'<a href="/study/" aria-current="page">Study groups</a>', content)


def test_your_sessions_lists_what_you_host_or_joined_with_a_calendar_link(client, host, viewer):
    joined = make_session(host, "Joined one", hours=48)
    register_for_event(user=viewer, event=joined)
    make_session(viewer, "Mine to host", hours=72)
    make_session(host, "Not mine", hours=30)
    content = page(client)
    panel = content[content.index('id="your-sessions"') : content.index('id="how-it-works"')]
    assert "Joined one" in panel and "Mine to host" in panel and "Not mine" not in panel
    assert f'href="{reverse("event_ics", args=[joined.pk])}">Add to calendar</a>' in panel


def test_your_sessions_says_so_when_empty_and_is_absent_when_signed_out(client, host):
    assert 'id="your-sessions"' not in page(client)
    client.force_login(make_user("newcomer"))
    assert "You haven&#x27;t joined or hosted a session yet." in page(client).replace("'", "&#x27;")


def test_no_matches_and_no_sessions_are_different_empty_states(client, host, viewer):
    assert "No study sessions yet." in page(client) and "Host a session" in page(client)
    make_session(host)
    none = page(client, course_tag="NOPE 0000")
    assert (
        "No sessions match those filters." in none
        and f'href="{reverse("study")}">Clear filters</a>' in none
    )


def test_the_view_keeps_its_existing_context_keys(client, host, viewer):
    response = client.get(reverse("study"))
    for key in (
        "sessions",
        "query",
        "course_tag",
        "meeting_mode",
        "selected_building_id",
        "open_only",
        "hosted_by_friends",
        "when",
        "meeting_mode_choices",
        "buildings",
    ):
        assert key in response.context, key


# --- queries stay constant --------------------------------------------------------------------------


def _queries(client):
    with CaptureQueriesContext(connection) as queries:
        client.get(reverse("study"))
    return len(queries)


def test_the_query_count_is_the_same_with_3_sessions_and_with_30(client, host, viewer):
    building = make_building()
    others = [make_user(f"o{i}") for i in range(4)]

    def add(count, offset):
        for index in range(count):
            session = make_session(
                others[index % 4], f"S{offset + index}", building=building, hours=2 + index
            )
            register_for_event(user=others[(index + 1) % 4], event=session)
            if index % 3 == 0:
                register_for_event(user=viewer, event=session)
        EventRegistration.objects.count()

    add(3, 0)
    client.get(reverse("study"))
    few = _queries(client)
    add(27, 3)
    many = _queries(client)
    assert Event.objects.filter(club__isnull=True).count() == 30
    assert many == few


def test_the_query_count_is_constant_for_a_signed_out_visitor_too(client, host):
    for index in range(3):
        make_session(host, f"S{index}")
    few = _queries(client)
    for index in range(27):
        make_session(host, f"T{index}")
    assert _queries(client) == few


def test_the_cards_helper_reads_counts_and_registrations_in_one_query_each(host, viewer):
    sessions = [make_session(host, f"S{i}") for i in range(10)]
    now = timezone.now()
    with CaptureQueriesContext(connection) as queries:
        study_cards.build_cards(viewer, sessions, now)
    reads = [q["sql"] for q in queries if "resources_eventregistration" in q["sql"]]
    assert len(reads) == 2  # grouped seat counts, and the viewer's own registrations


# --- stylesheet --------------------------------------------------------------------------------------


def test_the_study_styles_use_tokens_only_and_44px_targets():
    from pathlib import Path

    from django.conf import settings

    css = (Path(settings.BASE_DIR) / "static" / "css" / "account-pages.css").read_text("utf-8")
    study = css[css.index("Study groups: session cards") :]
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", study)
    for selector in ('.cc-study-filters input[type="search"],', ".cc-ses-note {", ".cc-check {"):
        block = study[study.index(selector) :][:420]
        assert re.search(r"min-height: 2\.75rem", block), selector


def test_cancelled_and_removed_registrations_do_not_take_a_seat(client, host, viewer):
    session = make_session(host, capacity=3)
    register_for_event(user=make_user("stays"), event=session)
    EventRegistration.objects.create(user=make_user("left"), event=session, status="cancelled")
    EventRegistration.objects.create(
        user=make_user("gone"), event=session, status="removed_by_officer"
    )
    assert "1 of 3 seats taken" in card(page(client), "Calc review")


def test_waitlisted_people_are_not_counted_as_taken_seats(client, host, viewer):
    session = make_session(host, capacity=3)
    register_for_event(user=make_user("seated"), event=session)
    for index, name in enumerate(("w1", "w2"), start=1):
        EventRegistration.objects.create(
            user=make_user(name), event=session, status="waitlisted", waitlist_position=index
        )
    assert "1 of 3 seats taken" in card(page(client), "Calc review")

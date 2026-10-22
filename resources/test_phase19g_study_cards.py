"""Phase 19g (Group B): Study groups cards.

docs/pipeline/group-b/17-phase19-remaining-plan.md Phase 5. The cards come
from resources.study_display.session_cards over the sessions study_list
already filtered with Group A's study_sessions_for; the existing /study/
filter tests live in test_friends_and_study_pages.py and stay unchanged.
"""

import datetime
import re

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from resources.friends import accept_friendship, request_friendship
from resources.models import Event, EventRegistration, UserAccount
from resources.study_display import session_cards, your_sessions

User = get_user_model()

# Measured on this branch before 19g (HEAD 1de716d) with the same 10-session
# fixture: 2 queries signed out, 6 signed in.
BASELINE_QUERIES = {False: 2, True: 6}


def _user(username, first_name=""):
    return User.objects.create_user(username=username, first_name=first_name)


def _session(host, title="Calc review", *, start_in=datetime.timedelta(hours=24), **extra):
    start = timezone.now() + start_in
    fields = {
        "club": None,
        "created_by": host,
        "title": title,
        "event_type": Event.EventType.STUDY_GROUP,
        "start_time": start,
        "end_time": start + datetime.timedelta(hours=2),
    }
    fields.update(extra)
    return Event.objects.create(**fields)


def _register(event, n, status=EventRegistration.Status.REGISTERED, prefix="seat"):
    for i in range(n):
        EventRegistration.objects.create(
            user=_user(f"{prefix}{event.pk}_{status}_{i}"),
            event=event,
            status=status,
            waitlist_position=i + 1 if status == EventRegistration.Status.WAITLISTED else None,
        )


def _card(content, title):
    """The rendered <li> card whose title is ``title``."""
    for card in re.findall(r'<li class="cc-rd-card cc-rd-session">.*?</li>', content, flags=re.S):
        if f">{title}</a>" in card:
            return card
    raise AssertionError(f"no card for {title}")


@pytest.mark.django_db
def test_seats_text_and_dots(client):
    host = _user("host")
    open_one = _session(host, "Open five", capacity=5, waitlist_cap=0)
    _register(open_one, 3)
    content = client.get(reverse("study")).content.decode()
    card = _card(content, "Open five")
    assert "3 of 5 seats taken" in card
    assert card.count("<i") == 5
    assert card.count('<i class="cc-rd-taken">') == 3


@pytest.mark.django_db
def test_full_session_offers_the_waitlist_or_a_disabled_full_button(client):
    host = _user("host")
    viewer = _user("viewer")
    with_room = _session(host, "With waitlist", capacity=5, waitlist_cap=3)
    _register(with_room, 5)
    _register(with_room, 2, EventRegistration.Status.WAITLISTED, prefix="wait")
    no_room = _session(host, "No waitlist", capacity=5, waitlist_cap=0)
    _register(no_room, 5, prefix="full")
    client.force_login(viewer)

    content = client.get(reverse("study")).content.decode()

    waitlist_card = _card(content, "With waitlist")
    assert "Full · 2 on waitlist" in waitlist_card
    assert f'action="/events/{with_room.pk}/register/"' in waitlist_card
    assert ">Join waitlist</button>" in waitlist_card
    full_card = _card(content, "No waitlist")
    assert re.search(r"<p[^>]*>Full</p>", full_card)
    assert "disabled>Full</button>" in full_card
    assert "/register/" not in full_card


@pytest.mark.django_db
def test_registered_viewer_host_and_anonymous_get_the_right_action(client):
    host = _user("host", "Hana")
    viewer = _user("viewer")
    session = _session(host, "Joined one", capacity=5)
    EventRegistration.objects.create(user=viewer, event=session)

    anonymous = _card(client.get(reverse("study")).content.decode(), "Joined one")
    assert 'href="/accounts/login/?next=/study/">Sign in to join</a>' in anonymous

    client.force_login(viewer)
    mine = _card(client.get(reverse("study")).content.decode(), "Joined one")
    assert "You&#x27;re in" in mine
    assert f'action="/events/{session.pk}/unregister/"' in mine
    assert ">Leave</button>" in mine

    client.force_login(host)
    hosting = _card(client.get(reverse("study")).content.decode(), "Joined one")
    assert f'href="/events/{session.pk}/">Manage</a>' in hosting
    assert "Hosted by Hana" in hosting


@pytest.mark.django_db
def test_waitlisted_and_invited_viewers():
    host = _user("host")
    viewer = _user("viewer")
    waiting = _session(host, "Waiting", capacity=1, waitlist_cap=2)
    invited = _session(host, "Invited")
    EventRegistration.objects.create(
        user=viewer, event=waiting, status=EventRegistration.Status.WAITLISTED, waitlist_position=1
    )
    EventRegistration.objects.create(
        user=viewer, event=invited, status=EventRegistration.Status.INVITED
    )
    cards = {
        c["event"].title: c for c in session_cards(viewer, [waiting, invited], now=timezone.now())
    }
    assert cards["Waiting"]["status_pill"]["text"] == "On the waitlist"
    assert cards["Waiting"]["action"]["label"] == "Leave waitlist"
    assert cards["Invited"]["action"] == {
        "kind": "link",
        "label": "Respond",
        "url": f"/events/{invited.pk}/",
    }


@pytest.mark.django_db
def test_starts_soon_and_happening_now_pills_use_the_frozen_now():
    host = _user("host")
    now = timezone.now()
    soon = _session(host, "Soon", start_in=datetime.timedelta(minutes=40))
    live = _session(host, "Live", start_in=datetime.timedelta(minutes=-30))
    cards = session_cards(None, [soon, live], now=now)
    assert cards[0]["status_pill"] == {"text": "Starts in 40 min", "tone": "rest"}
    assert cards[1]["status_pill"] == {"text": "Happening now", "tone": "rest"}


@pytest.mark.django_db
def test_later_sessions_show_a_mute_date_and_a_time_range():
    host = _user("host")
    local_now = timezone.localtime()
    tomorrow_nine = (local_now + datetime.timedelta(days=1)).replace(
        hour=9, minute=0, second=0, microsecond=0
    )
    session = Event.objects.create(
        club=None,
        created_by=host,
        title="Morning",
        start_time=tomorrow_nine,
        end_time=tomorrow_nine + datetime.timedelta(hours=2),
    )
    card = session_cards(None, [session], now=local_now)[0]
    assert card["status_pill"] == {"text": "Tomorrow, 9:00 AM", "tone": "mute"}
    assert card["time_text"] == "9:00 to 11:00 AM"
    assert card["seats_text"] == "0 going"
    assert card["dots"] is None


@pytest.mark.django_db
def test_host_avatar_uses_the_hosts_colour_or_green(client):
    blue_host = _user("bluehost", "Bea")
    UserAccount.objects.create(user=blue_host, avatar_color="blue", campus_id=100900)
    plain_host = _user("plainhost", "Pat")
    _session(blue_host, "Blue session")
    _session(plain_host, "Plain session")
    content = client.get(reverse("study")).content.decode()
    assert "cc-rd-avatar--blue" in _card(content, "Blue session")
    assert "cc-rd-avatar--green" in _card(content, "Plain session")


@pytest.mark.django_db
def test_friends_only_sessions_never_leak_into_cards_or_your_sessions(client):
    host = _user("host")
    friend = _user("friend")
    stranger = _user("stranger")
    request_friendship(requester=host, addressee=friend)
    accept_friendship(actor=friend, other=host)
    secret = _session(host, "Friends only chem", visibility=Event.Visibility.FRIENDS_ONLY)
    # A stale registration (say, from before an unfriending) must not surface it.
    EventRegistration.objects.create(user=stranger, event=secret)

    client.force_login(stranger)
    content = client.get(reverse("study")).content.decode()
    assert "Friends only chem" not in content
    assert your_sessions(stranger, now=timezone.now()) == []

    client.force_login(friend)
    shown = client.get(reverse("study")).content.decode()
    assert ">Friends only</span>" in _card(shown, "Friends only chem")


@pytest.mark.django_db
def test_your_sessions_lists_registered_upcoming_sessions_with_calendar_links(client):
    host = _user("host")
    viewer = _user("viewer")
    joined = _session(host, "Stats walkthrough", location_detail="Fretwell 100")
    past = _session(host, "Old one", start_in=datetime.timedelta(days=-2))
    for event in (joined, past):
        EventRegistration.objects.create(user=viewer, event=event)
    client.force_login(viewer)
    content = client.get(reverse("study")).content.decode()
    aside = content[content.index('id="cc-your-sessions"') :]
    assert "Stats walkthrough" in aside
    assert "Fretwell 100" in aside
    assert f'href="/events/{joined.pk}/calendar.ics">Add to calendar</a>' in aside
    assert "Old one" not in aside


@pytest.mark.django_db
def test_signed_out_aside_and_how_it_works_copy(client):
    content = client.get(reverse("study")).content.decode()
    assert "Sessions you join show up here." in content
    assert "If a session fills up and the host allows a waitlist" in content
    assert "No sessions match those filters." in content


@pytest.mark.django_db
def test_filter_bar_keeps_every_field_name_and_has_no_events_switch(client):
    client.force_login(_user("viewer"))
    content = client.get(reverse("study"), {"when": "today", "open": "1"}).content.decode()
    for name in ("q", "building", "when", "open", "course_tag", "meeting_mode", "friends"):
        assert f'name="{name}"' in content, name
    assert 'value="today" checked' in content
    assert 'name="open" value="1" checked' in content
    assert "<summary>More filters</summary>" in content
    # The Events | Study groups switch belongs to 19b.
    assert "cc-rd-seg" not in content
    assert 'class="cc-button" href="/study/new/">Host a session</a>' in content
    assert "css/redesign.css" in content.split("</head>")[0]


@pytest.mark.django_db
@pytest.mark.parametrize("signed_in", [False, True])
def test_query_count_stays_within_three_of_the_baseline(
    client, signed_in, django_assert_max_num_queries
):
    host = _user("host")
    viewer = _user("viewer")
    now = timezone.now()
    for i in range(10):
        event = Event.objects.create(
            club=None,
            created_by=host,
            title=f"S{i}",
            event_type="study_group",
            start_time=now + datetime.timedelta(hours=i + 1),
            end_time=now + datetime.timedelta(hours=i + 2),
            capacity=5,
            waitlist_cap=2,
        )
        if i % 2:
            EventRegistration.objects.create(user=viewer, event=event)
    if signed_in:
        client.force_login(viewer)
    with django_assert_max_num_queries(BASELINE_QUERIES[signed_in] + 3):
        assert client.get(reverse("study")).status_code == 200


@pytest.mark.django_db
def test_session_cards_with_no_sessions_makes_no_queries(django_assert_num_queries):
    with django_assert_num_queries(0):
        assert session_cards(None, [], now=timezone.now()) == []

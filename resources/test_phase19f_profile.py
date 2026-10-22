"""Phase 19f D (Group B): Profile intro, initials avatar colour, settings, My events.

docs/pipeline/group-b/17-phase19-remaining-plan.md Phase 4. UserAccount is a
new one-to-one model (migration 0024); a GET never creates a row, only a
valid intro post does. Users are password-free and use force_login.
"""

import datetime
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from resources.clubs import seed_default_roles
from resources.models import (
    Building,
    Club,
    ClubMembership,
    Event,
    EventRegistration,
    Favorite,
    Report,
    UserAccount,
)
from resources.profile_display import initials, my_events, stats

User = get_user_model()


def _student(username="jtest19", first_name="Jordan", last_name="Testuser"):
    return User.objects.create_user(username=username, first_name=first_name, last_name=last_name)


def _event(title, *, club=None, hours=24, **extra):
    start = timezone.now() + datetime.timedelta(hours=hours)
    return Event.objects.create(
        club=club,
        title=title,
        start_time=start,
        end_time=start + datetime.timedelta(hours=2),
        **extra,
    )


def _club(name="Chess"):
    club = Club.objects.create(name=name, status=Club.Status.APPROVED)
    seed_default_roles(club)
    return club


@pytest.mark.django_db
def test_profile_without_a_row_shows_green_initials_and_no_intro(client):
    """19f D said a GET creates no row; 19h-1 (plan Phase 6 task 9) replaced
    that with account_for, which creates one with a Campus Compass ID and
    nothing else: no intro, green."""
    user = _student()
    for i in range(3):
        Report.objects.create(user=user, target_type="resource", target_id=1, description=f"r{i}")
    client.force_login(user)

    content = client.get(reverse("profile")).content.decode()

    account = UserAccount.objects.get(user=user)
    assert (account.bio, account.avatar_color) == ("", "green")
    assert 'role="img" aria-label="JT">JT</span>' in content
    assert "cc-rd-avatar--green" in content
    assert "No intro yet." in content
    assert "Submissions this week: 3 of 25" in content
    assert 'data-theme-toggle aria-pressed="false" hidden' in content
    assert "css/redesign.css" in content.split("</head>")[0]


@pytest.mark.django_db
def test_no_signed_in_as_line_and_no_officer_tag_for_a_president(client):
    user = _student()
    club = _club()
    ClubMembership.objects.create(
        user=user, club=club, role=club.roles.get(rank=1), status=ClubMembership.Status.ACTIVE
    )
    client.force_login(user)
    content = client.get(reverse("profile")).content.decode()
    assert "Signed in as" not in content
    assert "Club officer" not in content
    assert ">Officer</span>" not in content
    assert "President" in content


@pytest.mark.django_db
def test_posting_an_intro_creates_the_row_and_shows_it(client):
    user = _student()
    client.force_login(user)
    response = client.post(reverse("profile_intro"), {"bio": "CS junior.", "avatar_color": "blue"})
    assert response.status_code == 302
    assert response.url == "/profile/#intro"
    account = UserAccount.objects.get(user=user)
    assert (account.bio, account.avatar_color) == ("CS junior.", "blue")

    content = client.get(reverse("profile")).content.decode()
    assert "CS junior." in content
    assert "cc-rd-avatar--blue" in content
    assert 'value="blue" checked' in content
    assert "Intro saved." in content


@pytest.mark.django_db
def test_invalid_intro_posts_rerender_with_errors_and_change_nothing(client):
    user = _student()
    client.force_login(user)

    too_long = client.post(reverse("profile_intro"), {"bio": "x" * 161, "avatar_color": "green"})
    assert too_long.status_code == 200
    assert "at most 160 characters" in too_long.content.decode()
    assert not UserAccount.objects.filter(user=user).exists()

    purple = client.post(reverse("profile_intro"), {"bio": "Hi", "avatar_color": "purple"})
    assert purple.status_code == 200
    assert "Select a valid choice" in purple.content.decode()
    assert not UserAccount.objects.filter(user=user).exists()


@pytest.mark.django_db
def test_invalid_post_leaves_an_existing_row_unchanged(client):
    user = _student()
    UserAccount.objects.create(user=user, bio="Before", avatar_color="red", campus_id=100500)
    client.force_login(user)
    client.post(reverse("profile_intro"), {"bio": "y" * 161, "avatar_color": "blue"})
    account = UserAccount.objects.get(user=user)
    assert (account.bio, account.avatar_color) == ("Before", "red")


@pytest.mark.django_db
def test_intro_route_is_post_only_and_signed_in_only(client):
    anonymous = client.post(reverse("profile_intro"), {"bio": "x", "avatar_color": "green"})
    assert anonymous.status_code == 302
    assert anonymous.url.startswith("/accounts/login/")
    client.force_login(_student())
    assert client.get(reverse("profile_intro")).status_code == 405


@pytest.mark.django_db
def test_my_events_pills_order_limit_and_see_all_link(client):
    user = _student()
    host = _student("host19", "Host", "Person")
    club = _club()
    going = _event("Club night", club=club, hours=5)
    joined = _event("Calc session", hours=6, created_by=host)
    waitlisted = _event("Full talk", club=club, hours=7, capacity=1, waitlist_cap=5)
    past = _event("Old meetup", club=club, hours=-30)
    later = _event("Much later", club=club, hours=48)
    EventRegistration.objects.create(user=user, event=going)
    EventRegistration.objects.create(user=user, event=joined)
    EventRegistration.objects.create(
        user=user, event=waitlisted, status=EventRegistration.Status.WAITLISTED, waitlist_position=1
    )
    EventRegistration.objects.create(user=user, event=past)
    EventRegistration.objects.create(user=user, event=later)

    rows = my_events(user, now=timezone.now())
    assert [r["event"].title for r in rows] == ["Club night", "Calc session", "Full talk"]
    assert [r["pill"]["text"] for r in rows] == ["Going", "Joined", "Waitlisted"]
    assert rows[1]["place"] == "study group"

    client.force_login(user)
    content = client.get(reverse("profile")).content.decode()
    assert "Old meetup" not in content
    assert "Much later" not in content
    assert 'href="/events/mine/">See all</a>' in content


@pytest.mark.django_db
def test_cancelled_event_shows_cancelled_and_building_is_the_place():
    user = _student()
    building = Building.objects.create(
        name="Fretwell",
        campus_number="9",
        latitude=Decimal("35.30"),
        longitude=Decimal("-80.73"),
        building_type="academic",
    )
    event = _event("Résumé workshop", club=_club(), building=building, status="cancelled")
    EventRegistration.objects.create(user=user, event=event)
    row = my_events(user, now=timezone.now())[0]
    assert row["pill"] == {"text": "Cancelled", "tone": "warn"}
    assert row["place"] == "Fretwell"


@pytest.mark.django_db
def test_stats_count_favourites_active_memberships_and_upcoming_registrations(client):
    user = _student()
    Favorite.objects.create(user=user, target_type="building", target_id=1)
    Favorite.objects.create(user=user, target_type="resource", target_id=2)
    active = _club("Active")
    ClubMembership.objects.create(user=user, club=active, status=ClubMembership.Status.ACTIVE)
    ClubMembership.objects.create(user=user, club=_club("Asked"))  # requested
    pending = Club.objects.create(name="Pending", status=Club.Status.PENDING)
    ClubMembership.objects.create(user=user, club=pending, status=ClubMembership.Status.ACTIVE)
    EventRegistration.objects.create(user=user, event=_event("Soon", club=active))

    assert stats(user, now=timezone.now()) == {"saved": 2, "clubs": 1, "events": 1}
    client.force_login(user)
    content = client.get(reverse("profile")).content.decode()
    assert '<strong>2</strong><span class="cc-rd-fine">Saved</span>' in content


@pytest.mark.django_db
def test_settings_rows_read_the_reminder_lead_and_ship_a_hidden_tips_switch(client):
    client.force_login(_student())
    content = client.get(reverse("profile")).content.decode()
    assert "Study session reminders arrive 30 minutes before they start." in content
    assert (
        'class="cc-rd-switch" role="switch" aria-checked="true" '
        'aria-labelledby="cc-pref-tips-label" data-pref="cc-tips-on-saved" hidden'
    ) in content
    assert "resources/profile-prefs.js" in content


@pytest.mark.django_db
def test_photo_and_intro_card_has_four_labelled_swatches_and_no_upload(client):
    client.force_login(_student())
    content = client.get(reverse("profile")).content.decode()
    assert 'id="intro"' in content
    for value, label in (("green", "Green"), ("blue", "Blue"), ("amber", "Amber"), ("red", "Red")):
        assert f'name="avatar_color" value="{value}"' in content
        assert f'<span class="cc-visually-hidden">{label}</span>' in content
    assert 'value="green" checked' in content
    assert 'maxlength="160"' in content
    assert "data-bio-count>0 / 160</span>" in content
    assert "Upload photo" not in content
    assert 'type="file"' not in content


def test_initials_fall_back_to_the_username():
    assert initials(User(username="zed", first_name="", last_name="")) == "ZE"
    assert initials(User(username="x", first_name="ana", last_name="ruiz")) == "AR"

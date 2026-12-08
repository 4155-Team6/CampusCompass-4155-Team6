"""Phase 7 Tasks 9-12 — event pages (resources/event_views.py,
resources/event_forms.py).

In its own file (not appended to tests.py) for the same reason
test_pwa.py and test_club_membership.py are: it merges without an
end-of-file conflict. Registration/waitlist logic itself is covered in
test_events.py; this file covers the views, forms and the "Post an event"
link on the club page that call into it.
"""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from resources.clubs import add_member, approve_club, register_club
from resources.events import register_for_event
from resources.models import Building, Event, EventRegistration

TEST_PASSWORD = "compass-test-pw-events"


def _student(username="student"):
    return get_user_model().objects.create_user(username=username, password=TEST_PASSWORD)


def _approved_club(name="Chess Club"):
    slug = name.lower().replace(" ", "-")
    president = _student(f"{slug}-pres")
    admin = _student(f"{slug}-admin")
    club = register_club(user=president, name=name)
    approve_club(club, approved_by=admin)
    return club, president


def _building():
    return Building.objects.create(
        name="Atkins Library",
        campus_number="0004",
        latitude=Decimal("35.305808"),
        longitude=Decimal("-80.732184"),
        building_type="academic",
    )


def _event(club, organizer, *, hours_from_now=24, **overrides):
    now = timezone.now()
    fields = {
        "club": club,
        "created_by": organizer,
        "title": "Demo Event",
        "start_time": now + timedelta(hours=hours_from_now),
        "end_time": now + timedelta(hours=hours_from_now + 2),
        "waitlist_cap": 10,
    }
    fields.update(overrides)
    return Event.objects.create(**fields)


# --- events_list -----------------------------------------------------------


@pytest.mark.django_db
def test_events_list_shows_a_public_event_but_hides_a_members_only_one_for_a_visitor(client):
    club, organizer = _approved_club()
    _event(club, organizer, title="Open Mixer", members_only=False)
    _event(club, organizer, title="Officers Only", members_only=True)

    content = client.get(reverse("events")).content.decode()

    assert "Open Mixer" in content
    assert "Officers Only" not in content


@pytest.mark.django_db
def test_events_list_search_filters_by_title_and_club_name(client):
    club, organizer = _approved_club()
    _event(club, organizer, title="Robotics Night")
    _event(club, organizer, title="Book Club Meetup")

    content = client.get(reverse("events"), {"q": "Robotics"}).content.decode()

    assert "Robotics Night" in content
    assert "Book Club Meetup" not in content


@pytest.mark.django_db
def test_events_list_hides_past_events_unless_asked_for(client):
    club, organizer = _approved_club()
    _event(club, organizer, title="Already Happened", hours_from_now=-48)

    default_content = client.get(reverse("events")).content.decode()
    with_past_content = client.get(reverse("events"), {"past": "1"}).content.decode()

    # The default page also holds the month grid, which does show past events.
    listing = default_content[default_content.index('<div class="cc-event-list">') :]
    assert "Already Happened" not in listing
    assert "Already Happened" in with_past_content[with_past_content.index("cc-event-list") :]


@pytest.mark.django_db
def test_events_list_empty_state(client):
    assert "Nothing scheduled" in client.get(reverse("events")).content.decode()


@pytest.mark.django_db
def test_events_list_type_filter_chips(client):
    """feature/event-type-filter, item 6: ?type= narrows the list to one
    EventType, an unrecognized value is ignored rather than erroring or
    matching nothing, and the chips report their own pressed state."""
    club, organizer = _approved_club()
    _event(club, organizer, title="Study Session", event_type=Event.EventType.STUDY)
    _event(club, organizer, title="Food Truck Rally", event_type=Event.EventType.FOOD)

    study_only = client.get(reverse("events"), {"type": "study"}).content.decode()
    unfiltered = client.get(reverse("events")).content.decode()
    bogus_type = client.get(reverse("events"), {"type": "not-a-real-type"}).content.decode()

    assert "Study Session" in study_only
    assert "Food Truck Rally" not in study_only
    assert 'name="type" value="study" class="cc-chip" aria-pressed="true"' in study_only
    assert "Study Session" in unfiltered and "Food Truck Rally" in unfiltered
    assert "Study Session" in bogus_type and "Food Truck Rally" in bogus_type


# --- event_detail ------------------------------------------------------------


@pytest.mark.django_db
def test_event_detail_404s_for_a_members_only_event_viewed_by_a_non_member(client):
    club, organizer = _approved_club()
    event = _event(club, organizer, members_only=True)
    client.force_login(_student("outsider"))

    response = client.get(reverse("event_detail", args=[event.pk]))

    assert response.status_code == 404


@pytest.mark.django_db
def test_event_detail_shows_register_button_for_a_signed_in_visitor(client):
    club, organizer = _approved_club()
    event = _event(club, organizer)
    client.force_login(_student())

    content = client.get(reverse("event_detail", args=[event.pk])).content.decode()

    assert f'action="{reverse("event_register", args=[event.pk])}"' in content
    assert ">Register<" in content


@pytest.mark.django_db
def test_event_detail_shows_officer_management_only_to_an_officer(client):
    club, organizer = _approved_club()
    event = _event(club, organizer)
    outsider = _student("outsider")
    add_member(actor=organizer, club=club, user=outsider)

    client.force_login(outsider)
    as_member = client.get(reverse("event_detail", args=[event.pk])).content.decode()
    client.force_login(organizer)
    as_officer = client.get(reverse("event_detail", args=[event.pk])).content.decode()

    assert "Cancel event" not in as_member
    assert "Cancel event" in as_officer


# --- event_register / event_unregister ---------------------------------------


@pytest.mark.django_db
def test_event_register_view_creates_a_registration_and_redirects(client):
    club, organizer = _approved_club()
    event = _event(club, organizer)
    student = _student()
    client.force_login(student)

    response = client.post(reverse("event_register", args=[event.pk]))

    assert response.status_code == 302
    assert response.url == reverse("event_detail", args=[event.pk])
    assert EventRegistration.objects.get(user=student, event=event).status == (
        EventRegistration.Status.REGISTERED
    )


@pytest.mark.django_db
def test_event_register_view_requires_sign_in(client):
    club, organizer = _approved_club()
    event = _event(club, organizer)

    response = client.post(reverse("event_register", args=[event.pk]))

    assert response.status_code == 302
    assert response.url.startswith(reverse("login"))


@pytest.mark.django_db
def test_event_register_view_refuses_get(client):
    club, organizer = _approved_club()
    event = _event(club, organizer)
    client.force_login(_student())

    assert client.get(reverse("event_register", args=[event.pk])).status_code == 405


@pytest.mark.django_db
def test_event_unregister_view_cancels_the_registration(client):
    club, organizer = _approved_club()
    event = _event(club, organizer)
    student = _student()
    register_for_event(user=student, event=event)
    client.force_login(student)

    client.post(reverse("event_unregister", args=[event.pk]))

    assert EventRegistration.objects.get(user=student, event=event).status == (
        EventRegistration.Status.CANCELLED
    )


# --- event_create / event_edit ------------------------------------------------


@pytest.mark.django_db
def test_event_create_is_forbidden_for_a_member_without_can_post_events(client):
    club, organizer = _approved_club()
    plain_member = _student("plain")
    add_member(actor=organizer, club=club, user=plain_member, role=club.roles.get(rank=5))
    client.force_login(plain_member)

    response = client.get(reverse("event_create", args=[club.pk]))

    assert response.status_code == 403


@pytest.mark.django_db
def test_event_create_view_creates_an_event_for_an_officer(client):
    club, organizer = _approved_club()
    building = _building()
    client.force_login(organizer)
    start = timezone.now() + timedelta(days=3)
    end = start + timedelta(hours=1)

    response = client.post(
        reverse("event_create", args=[club.pk]),
        {
            "title": "New Workshop",
            "description": "",
            "event_type": Event.EventType.STUDY,
            "building": building.pk,
            "location_detail": "",
            "start_time": start.strftime("%Y-%m-%dT%H:%M"),
            "end_time": end.strftime("%Y-%m-%dT%H:%M"),
            "capacity": "",
            "waitlist_cap": "0",
        },
    )

    assert response.status_code == 302
    event = Event.objects.get(title="New Workshop")
    assert event.club == club
    assert event.created_by == organizer


@pytest.mark.django_db
def test_event_form_rejects_an_end_time_before_the_start_time(client):
    club, organizer = _approved_club()
    building = _building()
    client.force_login(organizer)
    start = timezone.now() + timedelta(days=3)

    response = client.post(
        reverse("event_create", args=[club.pk]),
        {
            "title": "Backwards",
            "description": "",
            "event_type": Event.EventType.STUDY,
            "building": building.pk,
            "location_detail": "",
            "start_time": start.strftime("%Y-%m-%dT%H:%M"),
            "end_time": (start - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M"),
            "capacity": "",
            "waitlist_cap": "0",
        },
    )

    assert response.status_code == 200  # re-rendered with the error, not a redirect
    assert not Event.objects.filter(title="Backwards").exists()


# --- officer actions: cancel / reactivate / attendees -------------------------


@pytest.mark.django_db
def test_event_cancel_view_notifies_and_redirects(client):
    club, organizer = _approved_club()
    event = _event(club, organizer)
    client.force_login(organizer)

    response = client.post(reverse("event_cancel", args=[event.pk]))

    assert response.status_code == 302
    event.refresh_from_db()
    assert event.status == Event.Status.CANCELLED


@pytest.mark.django_db
def test_event_cancel_view_refuses_a_non_officer_with_403(client):
    club, organizer = _approved_club()
    event = _event(club, organizer)
    client.force_login(_student("outsider"))

    response = client.post(reverse("event_cancel", args=[event.pk]))

    assert response.status_code == 403
    event.refresh_from_db()
    assert event.status == Event.Status.ACTIVE


@pytest.mark.django_db
def test_event_attendee_remove_view(client):
    club, organizer = _approved_club()
    event = _event(club, organizer)
    student = _student()
    register_for_event(user=student, event=event)

    client.force_login(organizer)
    client.post(reverse("event_attendee_remove", args=[event.pk, student.pk]))

    assert EventRegistration.objects.get(user=student, event=event).status == (
        EventRegistration.Status.REMOVED_BY_OFFICER
    )


# --- my_events -----------------------------------------------------------------


@pytest.mark.django_db
def test_my_events_groups_by_status(client):
    club, organizer = _approved_club()
    registered_event = _event(club, organizer, title="Registered For")
    waitlisted_event = _event(club, organizer, title="Waitlisted For", capacity=1)
    student = _student()
    register_for_event(user=student, event=registered_event)
    register_for_event(user=organizer, event=waitlisted_event)
    register_for_event(user=student, event=waitlisted_event)

    client.force_login(student)
    content = client.get(reverse("my_events")).content.decode()

    assert "Registered For" in content
    assert "Waitlisted For" in content


@pytest.mark.django_db
def test_my_events_requires_sign_in(client):
    response = client.get(reverse("my_events"))
    assert response.status_code == 302
    assert response.url.startswith(reverse("login"))


# --- "Post an event" link on the club page -----------------------------------


@pytest.mark.django_db
def test_club_page_offers_post_an_event_only_to_someone_who_can_post_events(client):
    club, organizer = _approved_club()
    plain_member = _student("plain")
    add_member(actor=organizer, club=club, user=plain_member, role=club.roles.get(rank=5))

    client.force_login(plain_member)
    as_member = client.get(reverse("club_detail", args=[club.pk])).content.decode()
    client.force_login(organizer)
    as_officer = client.get(reverse("club_detail", args=[club.pk])).content.decode()

    assert "Post an event" not in as_member
    assert "Post an event" in as_officer
    assert f'{reverse("event_create_pick")}?club={club.pk}' in as_officer

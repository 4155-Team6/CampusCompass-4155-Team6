"""Phase 18 task 4 (Group A): Event.resource (nullable FK), the query behind the
resource page's upcoming events, and the migration. Query and context only: the
resource page's markup is Group B's."""

import itertools
from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from resources.clubs import add_member, approve_club, register_club
from resources.events import RESOURCE_EVENTS_SHOWN, upcoming_events_at_resource
from resources.friends import accept_friendship, request_friendship
from resources.models import Building, Club, Event, Resource
from resources.test_migration_helpers import migrate_to, migrate_to_latest

User = get_user_model()
_counter = itertools.count(1)
NOW = timezone.now().replace(microsecond=0)

_PLAIN_STATIC_STORAGE = override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
)


def make_user():
    return User.objects.create_user(username=f"p18evt-{next(_counter)}")


def make_resource(name="Group study room"):
    return Resource.objects.create(
        name=name, latitude=Decimal("35.3061"), longitude=Decimal("-80.7322")
    )


def make_club(status=Club.Status.APPROVED):
    return Club.objects.create(name=f"Club {next(_counter)}", status=status)


def make_event(resource, start_in=timedelta(hours=1), *, club=None, hours=2, **fields):
    start = NOW + start_in
    return Event.objects.create(
        club=club,
        resource=resource,
        title=fields.pop("title", f"Event {next(_counter)}"),
        start_time=start,
        end_time=start + timedelta(hours=hours),
        **fields,
    )


# --- the field -------------------------------------------------------------------


@pytest.mark.django_db
def test_an_event_has_no_resource_by_default_and_the_reverse_name_is_events():
    event = Event.objects.create(
        club=make_club(), title="Meeting", start_time=NOW, end_time=NOW + timedelta(hours=1)
    )
    assert event.resource is None
    room = make_resource()
    event.resource = room
    event.save()
    assert list(room.events.all()) == [event]


@pytest.mark.django_db
def test_deleting_a_resource_keeps_its_events():
    room = make_resource()
    event = make_event(room, club=make_club())
    room.delete()
    event.refresh_from_db()
    assert event.resource is None


@pytest.mark.django_db
def test_the_field_is_optional_in_forms_and_validation():
    field = Event._meta.get_field("resource")
    assert field.null and field.blank
    assert field.remote_field.on_delete.__name__ == "SET_NULL"


# --- the query -------------------------------------------------------------------


@pytest.mark.django_db
def test_lists_upcoming_events_at_that_resource_soonest_first():
    room, other = make_resource(), make_resource("Other room")
    club = make_club()
    later = make_event(room, timedelta(days=2), club=club)
    sooner = make_event(room, timedelta(hours=3), club=club)
    make_event(other, timedelta(hours=1), club=club)  # a different resource
    assert upcoming_events_at_resource(None, room, now=NOW) == [sooner, later]


@pytest.mark.django_db
def test_an_event_in_progress_counts_but_a_finished_one_does_not():
    room, club = make_resource(), make_club()
    running = make_event(room, timedelta(hours=-1), club=club, hours=3)
    make_event(room, timedelta(hours=-5), club=club, hours=2)  # ended 3h ago
    assert upcoming_events_at_resource(None, room, now=NOW) == [running]


@pytest.mark.django_db
@pytest.mark.parametrize("status", [Event.Status.CANCELLED, Event.Status.ARCHIVED])
def test_cancelled_and_archived_events_are_not_listed(status):
    room = make_resource()
    make_event(room, club=make_club(), status=status)
    assert upcoming_events_at_resource(None, room, now=NOW) == []


@pytest.mark.django_db
def test_an_unapproved_clubs_event_is_not_listed():
    room = make_resource()
    make_event(room, club=make_club(Club.Status.PENDING))
    assert upcoming_events_at_resource(None, room, now=NOW) == []


@pytest.mark.django_db
def test_members_only_events_show_to_members_only():
    room = make_resource()
    president = make_user()
    club = approve_club(register_club(user=president, name="Insiders"), approved_by=None)
    insider = make_user()
    add_member(actor=president, club=club, user=insider, role=club.roles.get(title="Member"))
    secret = make_event(room, club=club, members_only=True)
    assert upcoming_events_at_resource(None, room, now=NOW) == []
    assert upcoming_events_at_resource(make_user(), room, now=NOW) == []
    assert upcoming_events_at_resource(insider, room, now=NOW) == [secret]


@pytest.mark.django_db
def test_club_less_study_sessions_follow_their_visibility():
    room, host, friend = make_resource(), make_user(), make_user()
    request_friendship(requester=host, addressee=friend)
    accept_friendship(actor=friend, other=host)
    open_session = make_event(room, timedelta(hours=1), created_by=host)
    private = make_event(
        room, timedelta(hours=2), created_by=host, visibility=Event.Visibility.FRIENDS_ONLY
    )
    assert upcoming_events_at_resource(make_user(), room, now=NOW) == [open_session]
    assert upcoming_events_at_resource(friend, room, now=NOW) == [open_session, private]
    assert upcoming_events_at_resource(host, room, now=NOW) == [open_session, private]


@pytest.mark.django_db
def test_the_list_is_capped():
    room, club = make_resource(), make_club()
    for i in range(RESOURCE_EVENTS_SHOWN + 5):
        make_event(room, timedelta(hours=i + 1), club=club)
    assert len(upcoming_events_at_resource(None, room, now=NOW)) == RESOURCE_EVENTS_SHOWN
    assert len(upcoming_events_at_resource(None, room, now=NOW, limit=3)) == 3


# --- the resource page (context only) --------------------------------------------


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_the_resource_page_context_carries_the_upcoming_events(client):
    room, club = make_resource(), make_club()
    soon = make_event(room, timezone.now() - NOW + timedelta(hours=1), club=club)
    make_event(make_resource("Elsewhere"), timedelta(hours=1), club=club)
    response = client.get(reverse("resource_detail", args=[room.pk]))
    assert response.status_code == 200
    assert response.context["upcoming_events"] == [soon]


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_the_resource_page_still_renders_with_no_events(client):
    room = make_resource()
    response = client.get(reverse("resource_detail", args=[room.pk]))
    assert response.status_code == 200
    assert response.context["upcoming_events"] == []


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_the_events_query_adds_one_query_not_one_per_event(client, django_assert_max_num_queries):
    room, club = make_resource(), make_club()
    for i in range(8):
        make_event(room, timezone.now() - NOW + timedelta(hours=i + 1), club=club)
    url = reverse("resource_detail", args=[room.pk])
    client.get(url)  # warm any one-time caches
    with django_assert_max_num_queries(20) as few:
        client.get(url)
    for i in range(8):
        make_event(room, timezone.now() - NOW + timedelta(days=1, hours=i), club=club)
    with django_assert_max_num_queries(len(few.captured_queries)):
        client.get(url)  # more events, no more queries


# --- the migration and the seed ----------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_the_migration_keeps_existing_events_with_no_resource():
    try:
        old = migrate_to(("resources", "0021_officer_can_edit_club_info"))
        OldEvent, OldClub = old.get_model("resources", "Event"), old.get_model("resources", "Club")
        club = OldClub.objects.create(name="Old", status="approved")
        pk = OldEvent.objects.create(
            club=club, title="Old event", start_time=NOW, end_time=NOW + timedelta(hours=1)
        ).pk
        new = migrate_to(("resources", "0022_event_resource"))
        event = new.get_model("resources", "Event").objects.get(pk=pk)
        assert event.resource_id is None and event.title == "Old event"
    finally:
        migrate_to_latest()


@pytest.mark.django_db
def test_the_demo_seed_attaches_events_to_resources_and_a_rerun_changes_nothing():
    call_command("seed_demo", "--full", verbosity=0)
    attached = dict(Event.objects.filter(resource__isnull=False).values_list("pk", "resource_id"))
    assert len(attached) >= 30
    # The seeded sessions are in Atkins' study areas: the resource really is a place there.
    assert Building.objects.filter(resources__events__isnull=False).distinct().exists()
    call_command("seed_demo", "--full", verbosity=0)
    assert dict(Event.objects.filter(resource__isnull=False).values_list("pk", "resource_id")) == (
        attached
    )

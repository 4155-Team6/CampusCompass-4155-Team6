"""Phase 18 task 5 (Group A): the Screening model (showtimes at a resource such
as the Student Union Theater), its migration and admin registration. No UI."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from resources.models import Resource, Screening
from resources.test_migration_helpers import migrate_to, migrate_to_latest

NOW = timezone.now().replace(microsecond=0)

_PLAIN_STATIC_STORAGE = override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
)


def theater(name="Student Union Theater"):
    return Resource.objects.create(
        name=name, latitude=Decimal("35.3066"), longitude=Decimal("-80.7352")
    )


def screening(resource, title="Dune", start_in=timedelta(hours=3), **fields):
    return Screening.objects.create(
        resource=resource, title=title, start_time=NOW + start_in, **fields
    )


def test_the_model_has_exactly_the_plans_fields():
    names = {f.name for f in Screening._meta.get_fields() if not f.auto_created}
    assert names == {"resource", "title", "rating", "runtime_minutes", "synopsis", "start_time"}


@pytest.mark.django_db
def test_only_resource_title_and_start_time_are_required():
    room = theater()
    showing = Screening(resource=room, title="Dune", start_time=NOW)
    showing.full_clean()
    showing.save()
    showing.refresh_from_db()
    assert (showing.rating, showing.runtime_minutes, showing.synopsis) == ("", None, "")


@pytest.mark.django_db
def test_a_full_showtime_round_trips():
    room = theater()
    showing = screening(room, rating="PG-13", runtime_minutes=155, synopsis="A boy and a planet.")
    showing.refresh_from_db()
    assert (showing.rating, showing.runtime_minutes) == ("PG-13", 155)
    assert str(showing).startswith("Dune at Student Union Theater, ")


@pytest.mark.django_db
@pytest.mark.parametrize("runtime", [0, -5])
def test_a_non_positive_runtime_is_rejected(runtime):
    showing = Screening(resource=theater(), title="Dune", start_time=NOW, runtime_minutes=runtime)
    with pytest.raises(ValidationError) as caught:
        showing.full_clean()
    assert "runtime_minutes" in caught.value.message_dict


@pytest.mark.django_db
def test_a_title_is_required():
    with pytest.raises(ValidationError) as caught:
        Screening(resource=theater(), title="", start_time=NOW).full_clean()
    assert "title" in caught.value.message_dict


@pytest.mark.django_db
def test_the_same_film_at_the_same_time_and_place_cannot_be_added_twice():
    room = theater()
    screening(room, "Dune", timedelta(hours=3))
    with pytest.raises(IntegrityError), transaction.atomic():
        screening(room, "Dune", timedelta(hours=3))
    # A different time, a different film or a different place is fine.
    screening(room, "Dune", timedelta(hours=6))
    screening(room, "Arrival", timedelta(hours=3))
    screening(theater("Second Theater"), "Dune", timedelta(hours=3))
    assert Screening.objects.count() == 4


@pytest.mark.django_db
def test_showtimes_are_ordered_by_start_time_then_title():
    room = theater()
    late = screening(room, "A", timedelta(hours=9))
    b = screening(room, "B", timedelta(hours=2))
    a = screening(room, "A", timedelta(hours=2))
    assert list(Screening.objects.all()) == [a, b, late]
    assert list(room.screenings.all()) == [a, b, late]


@pytest.mark.django_db
def test_deleting_a_resource_deletes_its_showtimes_only():
    room, other = theater(), theater("Elsewhere")
    screening(room)
    kept = screening(other)
    room.delete()
    assert list(Screening.objects.all()) == [kept]


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_the_admin_lists_adds_filters_and_searches_showtimes(client):
    assert admin.site.is_registered(Screening)
    room = theater()
    screening(room, "Dune", rating="PG-13")
    screening(room, "Arrival", rating="PG")
    boss = get_user_model().objects.create_superuser("boss", "boss@example.edu", "pw")
    client.force_login(boss)
    changelist = reverse("admin:resources_screening_changelist")
    page = client.get(changelist)
    assert page.status_code == 200 and "Dune" in page.content.decode()
    assert client.get(reverse("admin:resources_screening_add")).status_code == 200
    only_dune = client.get(changelist, {"q": "Dune"}).content.decode()
    assert "Dune" in only_dune and "Arrival" not in only_dune
    only_pg = client.get(changelist, {"rating": "PG"}).content.decode()
    assert "Arrival" in only_pg and "Dune" not in only_pg


@pytest.mark.django_db(transaction=True)
def test_the_migration_creates_and_removes_the_table():
    try:
        before = migrate_to(("resources", "0022_event_resource"))
        assert "screening" not in {m._meta.model_name for m in before.get_models()}
        after = migrate_to(("resources", "0023_screening"))
        assert after.get_model("resources", "Screening").objects.count() == 0
    finally:
        migrate_to_latest()


@pytest.mark.django_db
def test_the_demo_seed_loads_the_theater_schedule_once():
    call_command("seed_demo", "--full", verbosity=0)
    theater_ = Resource.objects.get(name="Student Union Theater")
    shows = Screening.objects.filter(resource=theater_)
    first = shows.count()
    # Six weeks (Phase 20i): SCREENING_DAYS days x the showtimes a day (seed_demo_expansion_data).
    from resources.seed_demo_expansion_data import SCREENING_DAYS, SCREENING_HOURS

    assert first == SCREENING_DAYS * len(SCREENING_HOURS) == 126
    assert not shows.filter(rating="").exists()
    assert not shows.filter(runtime_minutes__isnull=True).exists()
    assert not shows.filter(synopsis="").exists()
    call_command("seed_demo", "--full", verbosity=0)
    assert Screening.objects.filter(resource=theater_).count() == first

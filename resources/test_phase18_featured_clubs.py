"""Phase 18 task 3 (Group A): featured_clubs(now). Acceptance: a signed-out
visitor sees up to 8 featured clubs, each with an event in the next 7 days, and
none that are pending."""

import itertools
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone

from resources.club_discovery import (
    FEATURED_CLUBS_LIMIT,
    FEATURED_WINDOW_DAYS,
    FeaturedClub,
    featured_clubs,
)
from resources.models import Club, Event

_counter = itertools.count(1)
NOW = timezone.now().replace(microsecond=0)


def club(name=None, status=Club.Status.APPROVED):
    return Club.objects.create(name=name or f"Club {next(_counter):03d}", status=status)


def event(club_, start_in, *, hours=2, **fields):
    start = NOW + start_in
    return Event.objects.create(
        club=club_,
        title=fields.pop("title", f"Event {next(_counter)}"),
        start_time=start,
        end_time=start + timedelta(hours=hours),
        **fields,
    )


def test_the_plans_numbers():
    assert (FEATURED_WINDOW_DAYS, FEATURED_CLUBS_LIMIT) == (7, 8)


@pytest.mark.django_db
def test_an_approved_club_with_an_event_this_week_is_featured_with_that_event():
    chess = club("Chess")
    soon = event(chess, timedelta(days=2))
    assert featured_clubs(NOW) == [FeaturedClub(chess, soon)]


@pytest.mark.django_db
def test_each_club_is_paired_with_its_soonest_event_whenever_it_was_created():
    chess = club("Chess")
    later = event(chess, timedelta(days=5))
    soonest = event(chess, timedelta(days=1))  # created second, starts first
    event(chess, timedelta(days=3))
    result = featured_clubs(NOW)
    assert len(result) == 1
    assert result[0].event == soonest and result[0].event != later


@pytest.mark.django_db
def test_clubs_are_ordered_by_their_soonest_event_then_by_name():
    zed, ann, mid = club("Zed"), club("Ann"), club("Mid")
    event(zed, timedelta(days=1))
    event(ann, timedelta(days=1))  # same start as Zed: name breaks the tie
    event(mid, timedelta(hours=5))
    assert [f.club.name for f in featured_clubs(NOW)] == ["Mid", "Ann", "Zed"]


@pytest.mark.django_db
def test_at_most_eight_clubs_and_they_are_the_soonest_eight():
    clubs = [club() for _ in range(11)]
    for i, c in enumerate(clubs):
        event(c, timedelta(hours=i + 1))
    result = featured_clubs(NOW)
    assert len(result) == 8
    assert [f.club for f in result] == clubs[:8]


@pytest.mark.django_db
@pytest.mark.parametrize("status", [Club.Status.PENDING, Club.Status.REJECTED])
def test_a_club_that_is_not_approved_is_never_featured(status):
    event(club(status=status), timedelta(days=1))
    assert featured_clubs(NOW) == []


@pytest.mark.django_db
@pytest.mark.parametrize("status", [Event.Status.CANCELLED, Event.Status.ARCHIVED])
def test_a_cancelled_or_archived_event_does_not_feature_its_club(status):
    event(club(), timedelta(days=1), status=status)
    assert featured_clubs(NOW) == []


@pytest.mark.django_db
def test_a_members_only_event_does_not_feature_a_club_but_a_public_one_does():
    only_members, mixed = club("Members"), club("Mixed")
    event(only_members, timedelta(days=1), members_only=True)
    event(mixed, timedelta(hours=1), members_only=True)  # soonest, but hidden
    public = event(mixed, timedelta(days=2))
    result = featured_clubs(NOW)
    assert [f.club for f in result] == [mixed]
    assert result[0].event == public


@pytest.mark.django_db
def test_a_club_less_study_session_is_not_a_club():
    Event.objects.create(
        club=None,
        title="Open study session",
        start_time=NOW + timedelta(hours=2),
        end_time=NOW + timedelta(hours=4),
    )
    assert featured_clubs(NOW) == []


@pytest.mark.django_db
def test_the_window_is_from_now_to_seven_days_inclusive():
    cases = {
        "just_started": timedelta(seconds=-1),
        "exactly_now": timedelta(0),
        "exactly_seven_days": timedelta(days=7),
        "one_second_past": timedelta(days=7, seconds=1),
    }
    clubs = {key: club(key) for key in cases}
    for key, offset in cases.items():
        event(clubs[key], offset)
    featured = {f.club.name for f in featured_clubs(NOW)}
    assert featured == {"exactly_now", "exactly_seven_days"}


@pytest.mark.django_db
def test_an_event_already_under_way_does_not_count_even_if_it_ends_later():
    event(club(), timedelta(hours=-1), hours=5)
    assert featured_clubs(NOW) == []


@pytest.mark.django_db
def test_now_defaults_to_the_current_time():
    event(club(), timedelta(hours=1))
    assert len(featured_clubs()) == 1
    Event.objects.all().update(start_time=timezone.now() - timedelta(days=1))
    assert featured_clubs() == []


@pytest.mark.django_db
def test_it_runs_one_query_however_many_clubs_there_are(django_assert_num_queries):
    for i in range(12):
        event(club(), timedelta(hours=i + 1))
    with django_assert_num_queries(1):
        result = featured_clubs(NOW)
        assert len(result) == 8
        assert all(f.club.name and f.event.title for f in result)  # no lazy loads


@pytest.mark.django_db
def test_the_seeded_demo_has_between_one_and_eight_approved_clubs_featured():
    call_command("seed_demo", "--full", verbosity=0)
    result = featured_clubs()
    assert 1 <= len(result) <= 8
    for featured in result:
        assert featured.club.status == Club.Status.APPROVED
        assert not featured.event.members_only
        assert featured.event.status == Event.Status.ACTIVE
        assert featured.event.club_id == featured.club.id
    starts = [f.event.start_time for f in result]
    assert starts == sorted(starts)
    assert all(timezone.now() <= s <= timezone.now() + timedelta(days=7) for s in starts)

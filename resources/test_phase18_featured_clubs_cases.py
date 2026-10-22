"""Phase 18 task 11 (Group E): ``featured_clubs()`` as the Clubs home relies on it. Complements
``test_phase18_featured_clubs.py`` (windows, queries, seeded demo) with the cases named in the
task: only featured clubs come back, the cap and ordering hold, unapproved clubs never show, and
nothing featured is a clean empty list."""

import itertools
from datetime import timedelta

import pytest
from django.utils import timezone

from resources.club_discovery import FEATURED_CLUBS_LIMIT, featured_clubs
from resources.models import Club, Event

pytestmark = pytest.mark.django_db
_n = itertools.count(1)
NOW = timezone.now().replace(microsecond=0)


def make_club(status=Club.Status.APPROVED, name=None):
    return Club.objects.create(name=name or f"Cases {next(_n):03d}", status=status)


def make_event(club, hours_from_now, **fields):
    start = NOW + timedelta(hours=hours_from_now)
    return Event.objects.create(
        club=club,
        title=f"E{next(_n)}",
        start_time=start,
        end_time=start + timedelta(hours=1),
        **fields,
    )


def test_returns_only_the_featured_clubs():
    featured = make_club()
    make_event(featured, 5)
    quiet = make_club()  # approved, but nothing coming up
    far = make_club()
    make_event(far, 24 * 30)  # an event next month does not feature a club this week
    assert [f.club for f in featured_clubs(NOW)] == [featured]
    assert quiet not in [f.club for f in featured_clubs(NOW)]
    assert far not in [f.club for f in featured_clubs(NOW)]


def test_the_cap_keeps_the_soonest_clubs():
    clubs = [make_club() for _ in range(FEATURED_CLUBS_LIMIT + 3)]
    for hours, club in enumerate(clubs, start=1):
        make_event(club, hours)
    result = featured_clubs(NOW)
    assert len(result) == FEATURED_CLUBS_LIMIT == 8
    assert [f.club for f in result] == clubs[:FEATURED_CLUBS_LIMIT]


def test_order_is_soonest_event_first_then_club_name():
    later, sooner = make_club(name="Zeta"), make_club(name="Alpha")
    tie_a, tie_b = make_club(name="Beta"), make_club(name="Aardvark")
    make_event(later, 10)
    make_event(sooner, 2)
    make_event(tie_a, 6)
    make_event(tie_b, 6)
    assert [f.club.name for f in featured_clubs(NOW)] == ["Alpha", "Aardvark", "Beta", "Zeta"]


@pytest.mark.parametrize("status", [Club.Status.PENDING, Club.Status.REJECTED])
def test_a_club_that_is_not_approved_is_excluded(status):
    hidden = make_club(status=status)
    make_event(hidden, 3)
    assert featured_clubs(NOW) == []


def test_a_cancelled_event_does_not_feature_its_club():
    club = make_club()
    make_event(club, 3, status=Event.Status.CANCELLED)
    assert featured_clubs(NOW) == []


def test_nothing_featured_is_an_empty_list_not_an_error():
    assert featured_clubs(NOW) == []
    make_club()  # an approved club with no events changes nothing
    assert featured_clubs(NOW) == []
    assert isinstance(featured_clubs(NOW), list)

"""Phase 18 task 10: the Showtimes tab on a place with screenings (the Student
Union Theater). resources.resource_page (upcoming_screenings, showtimes_by_day,
runtime_label, clean_tab), resources.student_views.resource_detail and
templates/resources/resource_detail.html."""

import itertools
from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from resources.models import Resource, Screening
from resources.resource_page import (
    SHOWTIMES_DAYS,
    clean_tab,
    runtime_label,
    showtimes_by_day,
    upcoming_screenings,
)

_counter = itertools.count(1)

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def plain_static_files(settings):
    """Render pages without needing a collected staticfiles manifest."""
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def theater(name="Student Union Theater"):
    return Resource.objects.create(
        name=name, latitude=Decimal("35.3083"), longitude=Decimal("-80.7336")
    )


def show(res, start_in=timedelta(days=1), **fields):
    return Screening.objects.create(
        resource=res,
        title=fields.pop("title", f"Film {next(_counter)}"),
        start_time=fields.pop("start_time", None) or timezone.now() + start_in,
        **fields,
    )


def page(client, res, **params):
    return client.get(reverse("resource_detail", args=[res.pk]), params).content.decode()


def tabs(html):
    start = html.index('class="cc-subtabs"')
    return html[start : html.index("</nav>", start)]


def panel(html):
    start = html.index('class="cc-tabpanel"')
    return html[start : html.index("</section>", start)]


# --- helpers ------------------------------------------------------------------------


def test_runtime_label():
    assert runtime_label(112) == "1 h 52 min"
    assert runtime_label(120) == "2 h"
    assert runtime_label(45) == "45 min"
    assert runtime_label(None) == runtime_label(0) == ""


def test_clean_tab_only_allows_showtimes_on_a_place_that_has_them():
    assert clean_tab("showtimes") == "overview"
    assert clean_tab(None) == "overview"
    assert clean_tab("showtimes", showtimes=True) == "showtimes"
    assert clean_tab(None, showtimes=True) == "showtimes"  # the default there
    assert clean_tab("junk", showtimes=True) == "showtimes"
    assert clean_tab("hours", showtimes=True) == "hours"


def test_upcoming_screenings_skips_started_and_far_off_showtimes():
    res = theater()
    show(res, -timedelta(minutes=5), title="Started")
    soon = show(res, timedelta(hours=3), title="Soon")
    later = show(res, timedelta(days=2), title="Later")
    show(res, timedelta(days=SHOWTIMES_DAYS, hours=1), title="Too far")
    show(theater("Other place"), timedelta(hours=1))
    assert upcoming_screenings(res) == [soon, later]


def test_showtimes_group_by_day_then_film_in_order_of_first_showing():
    tz = timezone.get_current_timezone()
    now = datetime(2026, 10, 22, 12, 0, tzinfo=tz)

    def at(day, hour, title):
        return Screening(
            title=title,
            rating="PG",
            runtime_minutes=100,
            start_time=datetime(2026, 10, day, hour, 0, tzinfo=tz),
        )

    days = showtimes_by_day(
        [
            at(22, 14, "Alpha"),
            at(22, 17, "Beta"),
            at(22, 20, "Alpha"),
            at(23, 18, "Beta"),
            at(25, 19, "Gamma"),
        ],
        now,
    )
    assert [d["label"] for d in days] == ["Today", "Tomorrow", "Sun, Oct 25"]
    assert [f["title"] for f in days[0]["films"]] == ["Alpha", "Beta"]
    assert [t.hour for t in days[0]["films"][0]["times"]] == [14, 20]
    assert days[0]["films"][0]["runtime"] == "1 h 40 min"
    assert days[0]["films"][0]["rating"] == "PG"


# --- the page -----------------------------------------------------------------------


def test_a_place_with_showtimes_opens_on_the_showtimes_tab(client):
    res = theater()
    show(
        res,
        timedelta(hours=2),
        title="The Iron Giant",
        rating="PG",
        runtime_minutes=86,
        synopsis="A boy befriends a giant robot.",
    )
    html = page(client, res)
    assert 'href="?tab=showtimes#tabs" aria-current="page"' in tabs(html)
    assert tabs(html).index("showtimes") < tabs(html).index("overview")
    shown = panel(html)
    assert "The Iron Giant" in shown
    assert '<span class="cc-pill cc-pill--mute">PG</span>' in shown
    assert "1 h 26 min" in shown
    assert "A boy befriends a giant robot." in shown
    assert "<time datetime=" in shown


def test_other_tabs_still_open_on_a_place_with_showtimes(client):
    res = theater()
    show(res, title="Spirited Away")
    html = page(client, res, tab="hours")
    assert 'href="?tab=hours#tabs" aria-current="page"' in tabs(html)
    assert "Spirited Away" not in panel(html)


def test_side_column_shows_the_next_showing_with_a_link_to_the_tab(client):
    res = theater()
    show(res, timedelta(days=2), title="Later film")
    show(res, timedelta(hours=1), title="Next film", rating="PG-13")
    html = page(client, res, tab="overview")
    aside = html[html.index('class="cc-resource-aside"') :]
    assert "Next showing" in aside
    card = aside[aside.index("Next showing") :]
    card = card[: card.index("</section>")]
    assert "Next film" in card and "PG-13" in card and "Later film" not in card
    assert 'href="?tab=showtimes#tabs"' in card


def test_a_place_without_showtimes_has_no_showtimes_tab(client):
    res = theater("Lounge")
    show(res, -timedelta(hours=1))  # already started
    html = page(client, res, tab="showtimes")
    assert "?tab=showtimes" not in html
    assert "Next showing" not in html
    assert 'href="?tab=overview#tabs" aria-current="page"' in tabs(html)


def test_the_query_count_does_not_grow_with_showtimes(client):
    res = theater()
    show(res)

    def queries():
        with CaptureQueriesContext(connection) as captured:
            client.get(reverse("resource_detail", args=[res.pk]))
        return len(captured)

    one = queries()
    for hours in range(2, 30):
        show(res, timedelta(hours=hours))
    assert queries() == one

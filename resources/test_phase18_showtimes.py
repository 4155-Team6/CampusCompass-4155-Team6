"""Phase 18 task 10 (Group B): the coming week's showtimes on a resource page's
Overview tab (resources.resource_page.showtimes, resource_detail.html). One test
per Phase C acceptance item in docs/pipeline/group-b/19-phase18-tasks-8-10-plan.md.

The clock is pinned to noon local time, so "Today" and "Tomorrow" never depend
on when the suite runs."""

import itertools
from datetime import datetime, time, timedelta
from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from resources.models import Resource, Screening
from resources.resource_page import runtime_text, showtimes

pytestmark = pytest.mark.django_db
_counter = itertools.count(1)


@pytest.fixture(autouse=True)
def plain_static_files(settings):
    """Render pages without needing a collected staticfiles manifest."""
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def now(monkeypatch):
    """Noon today, local time, as the page's clock."""
    noon = timezone.make_aware(datetime.combine(timezone.localdate(), time(12)))
    monkeypatch.setattr(timezone, "now", lambda: noon)
    return noon


def theater(name="Student Union Theater"):
    return Resource.objects.create(
        name=name, latitude=Decimal("35.3083"), longitude=Decimal("-80.7336")
    )


def screening(resource, start, **fields):
    fields.setdefault("title", f"Film {next(_counter)}")
    return Screening.objects.create(resource=resource, start_time=start, **fields)


def page(client, resource, tab=None):
    url = reverse("resource_detail", args=[resource.pk])
    return client.get(url, {"tab": tab} if tab else {}).content.decode()


@pytest.mark.parametrize("tab", [None, "overview"])
def test_the_overview_lists_todays_and_tomorrows_showtimes(client, now, tab):
    place = theater()
    screening(place, now + timedelta(hours=2), title="Dune", rating="PG-13", runtime_minutes=104)
    screening(place, now + timedelta(days=1), title="Paddington", synopsis="A bear in London.")
    content = page(client, place, tab)
    assert 'id="showtimes"' in content
    section = content[content.index('id="showtimes"') :]
    section = section[: section.index("</div>")]
    assert "Showtimes" in section
    assert section.index("Today") < section.index("Dune") < section.index("Tomorrow")
    assert section.index("Tomorrow") < section.index("Paddington")
    assert '<span class="cc-pill cc-pill--mute">PG-13</span>' in section
    assert "1 hr 44 min" in section
    assert "A bear in London." in section
    assert timezone.localtime(now + timedelta(hours=2)).strftime("%I:%M").lstrip("0") in section


def test_started_and_far_off_showtimes_are_left_out(client, now):
    place = theater()
    screening(place, now - timedelta(minutes=1), title="Already rolling")
    screening(place, now + timedelta(days=8), title="Next month")
    screening(place, now + timedelta(days=3), title="Midweek")
    content = page(client, place)
    assert "Already rolling" not in content
    assert "Next month" not in content
    assert "Midweek" in content


def test_a_week_with_nothing_on_says_so(client, now):
    place = theater()
    screening(place, now - timedelta(days=2), title="Last week")
    content = page(client, place)
    assert 'id="showtimes"' in content
    assert "No showtimes in the next 7 days." in content


def test_a_resource_without_screenings_has_no_showtimes_section(client, now):
    content = page(client, theater(name="Quiet Lounge"))
    assert 'id="showtimes"' not in content
    assert "Showtimes" not in content


def test_other_tabs_have_no_showtimes_and_events_are_unchanged(client, now):
    place = theater()
    screening(place, now + timedelta(hours=3), title="Dune")
    for tab in ("hours", "events", "reports"):
        assert 'id="showtimes"' not in page(client, place, tab), tab
    events = page(client, place, "events")
    assert "No upcoming events here." in events
    assert "Dune" not in events
    tabs = events[events.index('aria-label="About this place"') :]
    assert "cc-pill--mute" not in tabs[: tabs.index("</nav>")]


def test_the_query_count_does_not_grow_with_showtimes(client, now):
    place = theater()
    url = reverse("resource_detail", args=[place.pk])

    def queries():
        with CaptureQueriesContext(connection) as captured:
            assert client.get(url).status_code == 200
        return len(captured)

    for day in range(3):
        screening(place, now + timedelta(days=day, hours=1))
    three = queries()
    for day in range(3, 7):
        for hour in range(2, 6):
            screening(place, now + timedelta(days=day, hours=hour))
    assert Screening.objects.count() == 19
    screening(place, now + timedelta(days=1, hours=5))
    screening(place, now + timedelta(days=2, hours=5))
    assert queries() == three


def test_titles_and_synopses_are_escaped(client, now):
    place = theater()
    screening(place, now + timedelta(hours=1), title="<b>Bold</b>", synopsis="<i>Loud</i>")
    content = page(client, place)
    assert "<b>Bold</b>" not in content and "&lt;b&gt;Bold&lt;/b&gt;" in content
    assert "<i>Loud</i>" not in content and "&lt;i&gt;Loud&lt;/i&gt;" in content


def test_runtime_text_and_day_labels(now):
    assert [runtime_text(m) for m in (104, 120, 45, None, 60)] == [
        "1 hr 44 min",
        "2 hr",
        "45 min",
        "",
        "1 hr",
    ]
    place = theater()
    screening(place, now + timedelta(days=4), title="Later")
    labels = [day["label"] for day in showtimes(place, now)]
    later = timezone.localtime(now + timedelta(days=4))
    assert labels == [later.strftime("%a, %b ") + str(later.day)]
    assert showtimes(theater(name="Empty"), now) is None

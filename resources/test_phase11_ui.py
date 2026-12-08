"""Phase 11 (Group B): task 1 (Map -> Explore), task 2 (Events as a month
grid, week view or list; the study-session part waits on Phase 14), task 5
(Near Me category filter applied client-side) and task 6 (dark theme with
a remembered toggle).

In its own file (not appended to tests.py) for the same reason
test_phase7_events_ui.py is: it merges without an end-of-file conflict.
Task 5 and the toggle itself run in the browser, so those are checked
against the shipped JS/CSS source, the same way tests.py checks map.js.
"""

import re
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from resources.test_phase7_events_ui import _approved_club, _event
from resources.tests import _map_js_code

_PLAIN_STATIC_STORAGE = override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
)


def _static(path):
    return (Path(settings.BASE_DIR) / "static" / path).read_text("utf-8")


def _nav(content):
    return content[content.index('<nav class="cc-nav"') : content.index("</nav>")]


# --- Task 1: Map -> Explore ---------------------------------------------------


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
@pytest.mark.parametrize("url_name", ["landing", "map", "events", "saved", "profile"])
def test_the_nav_says_resources_and_never_map_or_explore(client, url_name):
    nav = _nav(client.get(reverse(url_name)).content.decode())
    assert "<span>Resources</span>" in nav
    assert not re.search(r">\s*(Map|Explore)\s*<", nav)  # Phase 20f: Explore became Resources
    # The route itself is unchanged, so installed PWAs and links keep working.
    assert f'href="{reverse("map")}"' in nav


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_the_resources_page_title(client):
    content = client.get(reverse("map")).content.decode()
    assert "<title>Campus Compass — Resources</title>" in content


# --- Task 5: Near Me category filter, client-side ----------------------------


def test_near_me_never_sends_categories_to_the_server():
    code = _map_js_code()
    fetch_fn = code[code.index("function fetchNearMe") : code.index("function walkLabel")]
    assert "category" not in fetch_fn


def test_changing_a_chip_rerenders_near_me_without_refetching():
    code = _map_js_code()
    on_change = code[code.index("function onFilterChange") : code.index("function clearFilter")]
    assert "if (nearMe) renderNearMe();" in on_change
    assert "fetchNearMe" not in on_change


def test_near_me_results_are_filtered_by_the_active_chips():
    code = _map_js_code()
    render = code[code.index("function renderNearMe") : code.index("function restoreNearMe")]
    assert "nearMe.results.filter(" in render
    assert "matchesFilter(r)" in render
    assert "shown.map(nearMeItem)" in render


def test_near_me_shows_the_top_20_only_after_the_chip_filter():
    from resources.views import NEAR_ME_LIMIT

    code = _map_js_code()
    render = code[code.index("function renderNearMe") : code.index("function restoreNearMe")]
    assert "var NEAR_ME_SHOWN = 20;" in code
    assert NEAR_ME_LIMIT >= 100  # the server returns more than the map shows
    filtered = render.index("nearMe.results.filter(")
    assert render.index(".slice(0, NEAR_ME_SHOWN)") > filtered
    assert render.index(".slice(0, NEAR_ME_SHOWN)") < render.index("shown.map(nearMeItem)")


# --- Task 6: dark theme -------------------------------------------------------


def _head(content):
    return content[: content.index("</head>")]


def _inline_head_scripts(head):
    return re.findall(r"<script>(.*?)</script>", head, flags=re.S)


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_the_saved_theme_is_applied_by_an_inline_script_in_the_head(client):
    # Phase 19a: inline (no request to wait for) so it runs before first paint.
    scripts = _inline_head_scripts(_head(client.get(reverse("landing")).content.decode()))
    theme = [code for code in scripts if "cc-theme" in code]
    assert len(theme) == 1
    code = theme[0]
    assert 'localStorage.getItem("cc-theme")' in code
    assert 'document.documentElement.setAttribute("data-theme", choice)' in code
    # Only light and dark set the attribute; "system" or nothing leaves it off so
    # the device decides.
    assert 'choice === "light" || choice === "dark"' in code
    assert "try {" in code and "catch (e)" in code  # storage can be blocked


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_the_theme_script_runs_on_every_page_and_theme_js_only_where_it_is_used(client):
    for name in ("landing", "map", "events", "club_list"):
        head = _head(client.get(reverse(name)).content.decode())
        assert any("cc-theme" in code for code in _inline_head_scripts(head)), name
        assert "theme.js" not in head, name
    head = _head(client.get(reverse("profile")).content.decode())
    assert re.search(r'<script src="[^"]*theme\.js" defer></script>', head)


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_profile_has_the_theme_selector_signed_out_and_signed_in(client):
    def check_selector():
        content = client.get(reverse("profile")).content.decode()
        start = content.index("data-theme-selector")
        group = content[start : content.index("</div>", start)]
        assert "hidden" in group.split(">")[0]  # shown by theme.js, so no-JS sees nothing
        choices = re.findall(
            r'data-theme-choice="(\w+)"[^>]*>\s*(?:<svg.*?</svg>)?\s*([^<]+)', group, re.S
        )
        assert [(value, label.strip()) for value, label in choices] == [
            ("light", "Light"),
            ("dark", "Dark"),
            ("system", "Match device"),
        ]
        assert group.count('aria-pressed="false"') == 3
        assert "data-theme-toggle" not in content  # the old two-state button is gone

    check_selector()  # signed out
    client.force_login(get_user_model().objects.create_user(username="themer"))
    check_selector()  # signed in


def test_theme_js_drives_the_three_choices_and_never_hides_a_failed_save():
    js = _static("theme.js")
    assert 'var KEY = "cc-theme";' in js
    assert "localStorage.getItem(KEY)" in js and "localStorage.setItem(KEY, choice)" in js
    # Light and dark set data-theme; system removes it so the device decides.
    assert 'root.setAttribute("data-theme", choice)' in js
    assert 'root.removeAttribute("data-theme")' in js
    # Both storage calls are guarded, and a failed save is told to the user.
    assert js.count("try {") == 2 and js.count("catch (e)") == 2
    assert "note.hidden = remembered" in js
    assert "[data-theme-selector]" in js and "[data-theme-choice]" in js
    assert '"aria-pressed"' in js


@pytest.mark.parametrize("css", ["css/site.css", "css/map.css"])
def test_dark_tokens_follow_the_toggle_and_the_device_setting(css):
    source = _static(css)
    # The device setting applies only while <html> has no data-theme at all
    # ("Match device" is no attribute)...
    assert ":root:not([data-theme])" in source
    # ...and the dark choice applies whatever the device says. The shared dark
    # tokens live in site.css (checked against docs/redesign/cc.css in
    # test_phase19a_theme_tokens.py); map.css only adds the map's own.
    assert ':root[data-theme="dark"]' in source


# --- Task 2: month / week / list ------------------------------------------------


def _local_day(event):
    return timezone.localtime(event.start_time).date()


def _events_page(client, **params):
    return client.get(reverse("events"), params).content.decode()


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_with_no_view_chosen_the_page_carries_both_list_and_month(client):
    club, organizer = _approved_club()
    _event(club, organizer, title="Board Game Night")
    content = _events_page(client)
    assert 'class="cc-events cc-events--auto"' in content
    assert '<table class="cc-cal">' in content
    assert 'class="cc-event-list"' in content
    assert content.count("Board Game Night") == 2  # once in each


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_the_same_event_appears_in_list_week_and_month(client):
    club, organizer = _approved_club()
    event = _event(club, organizer, title="Robotics Demo", hours_from_now=48)
    day = _local_day(event)
    detail = reverse("event_detail", args=[event.pk])

    listed = _events_page(client, view="list")
    week = _events_page(client, view="week", week=day.isoformat())
    month = _events_page(client, view="month", month=day.strftime("%Y-%m"))
    for content in (listed, week, month):
        assert f'href="{detail}"' in content
        assert "Robotics Demo" in content
    assert '<table class="cc-cal">' not in listed
    assert '<table class="cc-cal">' not in week
    assert 'class="cc-event-list"' not in month


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_week_and_month_only_show_their_own_dates(client):
    club, organizer = _approved_club()
    soon = _event(club, organizer, title="Soon Event", hours_from_now=24)
    later = _event(club, organizer, title="Much Later Event", hours_from_now=24 * 70)

    week = _events_page(client, view="week", week=_local_day(soon).isoformat())
    assert "Soon Event" in week and "Much Later Event" not in week

    month = _events_page(client, view="month", month=_local_day(later).strftime("%Y-%m"))
    assert "Much Later Event" in month and "Soon Event" not in month


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_calendar_views_keep_the_list_filters(client):
    club, organizer = _approved_club()
    event = _event(club, organizer, title="Chess Ladder", hours_from_now=24)
    _event(club, organizer, title="Ice Cream Social", hours_from_now=25)
    content = _events_page(client, view="week", week=_local_day(event).isoformat(), q="Ladder")
    assert "Chess Ladder" in content
    assert "Ice Cream Social" not in content
    # Switching view or paging carries the search along.
    assert "q=Ladder" in content[content.index('aria-label="Events view"') :]


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_a_past_event_is_in_the_month_grid_unless_past_is_off(client):
    club, organizer = _approved_club()
    past = _event(club, organizer, title="Last Week's Meetup", hours_from_now=-24 * 7)
    month = _local_day(past).strftime("%Y-%m")
    assert "Last Week" in _events_page(client, view="month", month=month)
    assert "Last Week" not in _events_page(client, view="month", month=month, past="0")
    assert "Last Week" in _events_page(client, view="month", month=month, past="1")


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_bad_view_and_date_params_fall_back_instead_of_failing(client):
    response = client.get(reverse("events"), {"view": "decade", "month": "13-xx", "week": "soon"})
    assert response.status_code == 200
    response = client.get(reverse("events"), {"view": "month", "month": "2026-13"})
    assert response.status_code == 200


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
@pytest.mark.parametrize(
    "params",
    [
        {"view": "month", "month": "9999-12"},
        {"view": "month", "month": "0001-01"},
        {"view": "week", "week": "9999-12-31"},
        {"view": "week", "week": "0001-01-01"},
    ],
)
def test_extreme_years_in_paging_params_fall_back_instead_of_a_500(client, params):
    # These used to raise "year out of range" in the month grid / week builder.
    response = client.get(reverse("events"), params)
    assert response.status_code == 200


def test_paging_years_outside_the_supported_range_fall_back_to_today():
    from datetime import date

    from resources.event_views import (
        MAX_PAGE_YEAR,
        MIN_PAGE_YEAR,
        _parse_day,
        _parse_month,
    )

    today = date(2026, 10, 15)
    assert (MIN_PAGE_YEAR, MAX_PAGE_YEAR) == (1900, 2200)
    assert _parse_month("9999-12", today) == date(2026, 10, 1)
    assert _parse_month("1899-12", today) == date(2026, 10, 1)
    assert _parse_month("1900-01", today) == date(1900, 1, 1)
    assert _parse_month("2200-12", today) == date(2200, 12, 1)
    assert _parse_day("0001-01-01", today) == today
    assert _parse_day("2201-01-01", today) == today
    assert _parse_day("2200-12-31", today) == date(2200, 12, 31)


def test_week_starts_on_sunday():
    from datetime import date

    from resources.event_views import _sunday_of

    assert _sunday_of(date(2026, 10, 15)) == date(2026, 10, 11)  # a Thursday
    assert _sunday_of(date(2026, 10, 11)) == date(2026, 10, 11)

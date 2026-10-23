"""Phase 19d: the Events page as a filter rail beside the calendar, with Browse clubs and
Post event at the top, bordered chips and "+N more" (docs/redesign/Events-*.dc.html)."""

import re
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from resources.clubs import add_member
from resources.models import Event
from resources.test_phase7_events_ui import _approved_club, _event

SITE = (Path(settings.BASE_DIR) / "static" / "css" / "site.css").read_text("utf-8")
EVENTS_JS = (Path(settings.BASE_DIR) / "static" / "resources" / "events.js").read_text("utf-8")

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    """Render {% static %} without needing collectstatic's manifest."""
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


MONTH = "2031-03"


def page(client, **params):
    return client.get(reverse("events"), params).content.decode()


def at(day, hour=18, month=3):
    return timezone.make_aware(datetime(2031, month, day, hour))


def on_day(club, organizer, day, title, hour=18, **extra):
    start = at(day, hour)
    return _event(
        club, organizer, title=title, start_time=start, end_time=start + timedelta(hours=1), **extra
    )


def head(content):
    return content[content.index('<header class="cc-events-head">') :][:2500]


def rail(content):
    start = content.index('<form method="get" class="cc-rail"')
    return content[start : content.index("</form>", start)]


def block(css, header):
    open_at = css.index("{", css.index(header))
    depth, i = 1, open_at + 1
    while depth:
        depth += {"{": 1, "}": -1}.get(css[i], 0)
        i += 1
    return css[open_at + 1 : i - 1]


# --- header: Browse clubs and Post event ------------------------------------------


def test_browse_clubs_is_at_the_top_for_everyone(client):
    top = head(page(client))
    assert f'href="{reverse("club_list")}"' in top
    assert "Browse clubs" in top
    assert "Post event" not in top


def test_post_event_is_hidden_from_signed_out_visitors_and_plain_students(client):
    club, president = _approved_club()
    plain = get_user_model().objects.create_user(username="plain")
    add_member(actor=president, club=club, user=plain, role=club.roles.get(title="Member"))
    assert "Post event" not in page(client)
    client.force_login(plain)
    assert "Post event" not in page(client)


def test_post_event_links_to_the_one_club_the_viewer_can_post_for(client):
    club, president = _approved_club()
    client.force_login(president)
    top = head(page(client))
    assert "Post event" in top
    assert f'href="{reverse("event_create", args=[club.pk])}"' in top
    assert "cc-post-menu" not in top  # no picker when there is only one club


def test_post_event_lists_each_club_when_the_viewer_can_post_for_several(client):
    first, president = _approved_club("Chess Club")
    second, _ = _approved_club("Film Society")
    add_member(
        actor=second.memberships.get(role__rank=1).user,
        club=second,
        user=president,
        role=second.roles.get(title="Officer"),
    )
    client.force_login(president)
    top = head(page(client))
    assert 'class="cc-post-menu"' in top
    for club in (first, second):
        assert f'href="{reverse("event_create", args=[club.pk])}"' in top


# --- the filter rail --------------------------------------------------------------


def test_the_rail_renders_every_existing_filter_with_its_query_parameter(client):
    club, president = _approved_club()
    on_day(club, president, 12, "Rail Event")
    content = page(client)
    form = rail(content)
    assert 'name="q"' in form
    assert 'name="sort"' in form
    assert 'name="past"' in form
    assert 'name="club"' in form and f'value="{club.pk}"' in form
    assert 'name="type" value="study"' in form
    assert '<details class="cc-filters" open>' in form  # open: works without JavaScript
    assert "<summary>" in form and "Filters" in form


def test_the_rail_keeps_the_view_and_date_it_was_submitted_from(client):
    month_form = rail(page(client, view="month", month=MONTH))
    assert f'<input type="hidden" name="month" value="{MONTH}">' in month_form
    week_form = rail(page(client, view="week", week="2031-03-09"))
    assert '<input type="hidden" name="week" value="2031-03-09">' in week_form


def test_the_rail_shows_the_applied_filters(client):
    club, president = _approved_club()
    on_day(club, president, 12, "Match Me", event_type="study")
    form = rail(page(client, q="Match", club=club.pk, type="study", past="1", sort="newest"))
    assert 'value="Match"' in form
    assert re.search(rf'<input type="checkbox" name="club" value="{club.pk}" checked>', form)
    assert re.search(r'name="past" value="1" checked', form)
    assert '<option value="newest" selected>' in form
    assert 'name="type" value="study" class="cc-chip" aria-pressed="true"' in form


def test_my_events_is_a_rail_link_only_when_signed_in(client):
    assert reverse("my_events") not in rail(page(client))
    client.force_login(get_user_model().objects.create_user(username="mine"))
    assert f'href="{reverse("my_events")}"' in rail(page(client))


def test_many_clubs_are_one_scrolling_list_not_a_show_more_button(client):
    """Phase 20k: the "Show N more" fold is gone; every club is in the one fixed-height list."""
    for number in range(7):
        club, president = _approved_club(f"Club Number {number}")
        on_day(club, president, 10 + number, f"Event {number}")
    form = rail(page(client))
    assert "more</summary>" not in form and "cc-more-clubs" not in form
    assert form.count('type="checkbox" name="club"') == 7


# --- Previous / Today / Next carry the filters ------------------------------------


def test_month_buttons_keep_the_current_filters(client):
    club, president = _approved_club()
    on_day(club, president, 12, "Keep Me", event_type="study")
    content = page(client, view="month", month=MONTH, q="Keep", club=club.pk, type="study")
    nav = content[content.index("cc-toolbar-nav--month") :][:3000]
    hrefs = re.findall(r'href="([^"]+)"', nav)[:3]
    assert [("month=2031-02" in h, "month=2031-04" in h) for h in (hrefs[0], hrefs[2])] == [
        (True, False),
        (False, True),
    ]
    today_month = timezone.localdate().replace(day=1).strftime("%Y-%m")
    assert f"month={today_month}" in hrefs[1]
    for href in hrefs:
        assert "view=month" in href
        assert "q=Keep" in href and f"club={club.pk}" in href and "type=study" in href
    assert (
        "Previous month</a>" in nav and ">Today</a>" in nav and re.search(r"Next month\s*<svg", nav)
    )


def test_week_buttons_keep_the_current_filters(client):
    nav = page(client, view="week", week="2031-03-09", q="Hi", past="1")
    nav = nav[nav.index("cc-toolbar-nav--week") :][:3000]
    hrefs = re.findall(r'href="([^"]+)"', nav)[:3]
    assert "week=2031-03-02" in hrefs[0] and "week=2031-03-16" in hrefs[2]
    for href in hrefs:
        assert "view=week" in href and "q=Hi" in href and "past=1" in href


def test_the_view_switch_marks_the_current_view_and_keeps_filters(client):
    content = page(client, view="week", q="Hi")
    switch = content[content.index('aria-label="Events view"') :][:1200]
    assert re.search(r'href="\?view=week[^"]*q=Hi[^"]*" aria-current="true">Week<', switch)
    assert 'aria-current="true">List' not in switch


# --- chips, today and "+N more" -----------------------------------------------------


def test_event_chips_are_real_links_to_the_event(client):
    club, president = _approved_club()
    event = on_day(club, president, 12, "Chip Event", event_type="food")
    content = page(client, view="month", month=MONTH)
    assert re.search(
        rf'<a class="cc-cal-event cc-cal-event--food" href="{reverse("event_detail", args=[event.pk])}">'
        r'<span>6:00p</span> <span class="cc-cal-title">Chip Event</span></a>',
        content,
    )


def test_a_day_with_more_than_three_events_shows_two_and_plus_n_more(client):
    club, president = _approved_club()
    for number in range(5):
        on_day(club, president, 12, f"Crowded {number}", hour=9 + number)
    on_day(club, president, 13, "Quiet Day")
    content = page(client, view="month", month=MONTH)
    assert content.count('class="cc-cal-event ') == 3  # 2 on the 12th + 1 on the 13th
    assert "Crowded 0" in content and "Crowded 1" in content and "Crowded 2" not in content
    more = re.search(r'<a class="cc-cal-more" href="([^"]+)">\+3 more', content)
    assert more
    # ...and it lands on that day in the week view, which lists all five.
    assert "view=week" in more.group(1) and "week=2031-03-09" in more.group(1)
    assert more.group(1).endswith("#day-2031-03-12")
    week = page(client, view="week", week="2031-03-09")
    assert 'id="day-2031-03-12"' in week and all(f"Crowded {n}" in week for n in range(5))


def test_three_events_on_a_day_all_fit_without_plus_n_more(client):
    club, president = _approved_club()
    for number in range(3):
        on_day(club, president, 12, f"Fits {number}", hour=9 + number)
    content = page(client, view="month", month=MONTH)
    assert content.count("Fits ") == 3
    assert "cc-cal-more" not in content


def test_plus_n_more_keeps_the_filters(client):
    club, president = _approved_club()
    for number in range(4):
        on_day(club, president, 12, f"Study {number}", hour=9 + number, event_type="study")
    content = page(client, view="month", month=MONTH, type="study")
    more = re.search(r'<a class="cc-cal-more" href="([^"]+)"', content).group(1)
    assert "type=study" in more


def test_todays_date_is_marked_and_cancelled_events_are_struck(client):
    club, president = _approved_club()
    today = timezone.localdate()
    event = _event(club, president, title="Called Off", status=Event.Status.CANCELLED)
    content = page(client, view="month", month=timezone.localtime().strftime("%Y-%m"))
    assert content.count('aria-current="date"') == 1
    assert re.search(rf'<span class="cc-cal-date" aria-current="date">{today.day}</span>', content)
    if timezone.localtime(event.start_time).month == today.month:
        assert "cc-cal-event--cancelled" in content


# --- list, week, empty and signed-out -----------------------------------------------


def test_list_and_week_rows_are_cards_with_a_real_link(client):
    club, president = _approved_club()
    event = on_day(club, president, 12, "Card Event", event_type="social")
    detail = reverse("event_detail", args=[event.pk])
    for params in ({"view": "list"}, {"view": "week", "week": "2031-03-09"}):
        content = page(client, **params)
        assert f'<a class="cc-evlink" href="{detail}">Card Event</a>' in content
        assert "cc-evtype--social" in content and ">Social<" in content
        assert 'class="cc-when"' in content


def test_the_pages_render_for_a_signed_out_visitor_in_every_view(client):
    for params in ({}, {"view": "list"}, {"view": "week"}, {"view": "month"}):
        response = client.get(reverse("events"), params)
        assert response.status_code == 200
        assert "Browse clubs" in response.content.decode()


def test_a_month_with_no_events_says_so_and_still_renders_the_grid(client):
    content = page(client, view="month", month="2031-07")
    assert '<table class="cc-cal">' in content
    assert "Nothing scheduled in July 2031" in content
    assert "cc-cal-event " not in content
    assert "0 events" in content


def test_an_empty_month_with_filters_offers_to_clear_them(client):
    content = page(client, view="month", month="2031-07", q="zzz")
    assert "matching those filters" in content
    assert "clear the filters" in content


def test_the_event_total_counts_what_the_filters_match(client):
    club, president = _approved_club()
    on_day(club, president, 12, "Alpha")
    on_day(club, president, 13, "Beta")
    assert "2 events" in head(page(client))
    assert "1 event matching your filters" in head(page(client, q="Alpha"))


def test_the_week_strip_links_each_day_and_marks_today(client):
    club, president = _approved_club()
    on_day(club, president, 12, "Strip Event")
    content = page(client, view="week", week="2031-03-09")
    strip = content[content.index('class="cc-weekstrip"') : content.index('<div class="cc-events"')]
    assert strip.count("<li>") == 7
    assert 'href="?view=week&amp;week=2031-03-09#day-2031-03-12"' in strip
    assert (
        "Wednesday, March 12, 1 event" in strip
        or "Wednesday, March 12, 1 event" in strip.replace("\n", " ")
    )
    # the default view carries the strip too, so the phone's list view has it
    assert 'class="cc-weekstrip"' in page(client)
    assert 'class="cc-weekstrip"' not in page(client, view="month")


# --- stylesheet and script contract ---------------------------------------------------


def test_the_filters_collapse_on_phones_only_and_stay_native_details():
    assert "display: none;" in block(
        block(SITE, "@media (min-width: 760px) {\n  .cc-events-layout"), ".cc-filters > summary"
    )
    assert "max-width: 759px" in EVENTS_JS and "filters.open = false" in EVENTS_JS
    # reopened when the window grows past the phone breakpoint, where the summary is hidden
    assert "filters.open = true" in EVENTS_JS


def test_chips_and_today_use_tokens_only():
    css = SITE[SITE.index("Events page (Phase 11 task 2") : SITE.index("Clubs home (Phase 18")]
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", css)
    chip = block(css, ".cc-cal-event {")
    assert "border: 1px solid var(--line-strong)" in chip and "border-radius: 7px" in chip
    assert "background: var(--accent)" in block(css, ".cc-cal-today .cc-cal-date")
    assert "border-radius: 999px" in block(css, ".cc-cal-date {\n  display")


def test_phone_tap_targets_are_at_least_44px():
    css = SITE[SITE.index("Events page (Phase 11 task 2") : SITE.index("Clubs home (Phase 18")]
    for selector in (".cc-navbtn {", ".cc-icon-btn {", ".cc-check {", ".cc-apply {"):
        assert re.search(r"(min-height|height): 2\.75rem", block(css, selector)), selector
    assert "min-height: 2.75rem" in block(css, ".cc-view-switch .cc-chip {") or "2.75rem" in block(
        css, "@media (max-width: 759px)"
    )


# --- bugs the real-browser check found ------------------------------------------------


def test_the_icon_and_text_browse_clubs_buttons_hide_with_enough_specificity():
    """`.cc-button`/`.cc-icon-btn` set display later or more specifically, so a bare
    `.cc-browse-*` rule lost: both Browse clubs buttons showed (and tabbed) at once."""
    wide = block(SITE, "@media (max-width: 759px) {\n  .cc-events-actions .cc-browse-wide")
    assert "display: none" in wide
    base = block(SITE, ".cc-rail-searchrow .cc-browse-narrow {")
    assert "display: none" in base
    assert ".cc-rail-searchrow .cc-browse-narrow {\n    display: inline-flex" in SITE


def test_the_layout_grid_has_a_shrinkable_column_so_the_month_grid_cannot_widen_the_page():
    """Without minmax(0, 1fr) the grid's one column grew to the month grid's min-width and
    the phone's month view scrolled sideways."""
    assert "grid-template-columns: minmax(0, 1fr)" in block(SITE, ".cc-events-layout {")


def test_the_events_study_groups_switch_is_a_44px_tap_target():
    assert "min-height: 2.75rem" in block(SITE, ".cc-switch a {")


def test_a_long_event_title_is_cut_with_an_ellipsis_inside_its_chip():
    """Found in the browser: the chip's title was clipped mid-letter, because a flex
    container cannot ellipsize its own text node."""
    assert "text-overflow: ellipsis" in block(SITE, ".cc-cal-title {")

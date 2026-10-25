"""Phase 20k step 2: the Events rail's club filter (docs/redesign/Events-Clubs-Filter.dc.html):
multi-select, removable chips, "Mine" tags and this month's counts in one scrolling list."""

import re
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from resources.clubs import add_member
from resources.test_phase7_events_ui import _approved_club, _event

pytestmark = pytest.mark.django_db
STATIC = Path(settings.BASE_DIR) / "static"


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def mid_month(months_ahead=0):
    """Noon on the 15th of this month (or a later one), local time: never depends on today's date."""
    today = timezone.localdate()
    month = today.month - 1 + months_ahead
    return timezone.make_aware(datetime(today.year + month // 12, month % 12 + 1, 15, 12))


def post_event(club, organizer, title, when=None, **extra):
    start = when or mid_month()
    return _event(
        club, organizer, title=title, start_time=start, end_time=start + timedelta(hours=1), **extra
    )


def page(client, **params):
    return client.get(reverse("events"), params).content.decode()


def club_filter(html):
    start = html.index("data-club-filter")
    return html[start : html.index('<button type="submit" class="cc-button cc-apply">', start)]


def rows(html):
    """[(name, count, mine)] in page order."""
    out = []
    for block in re.findall(r'<label class="cc-clubrow".*?</label>', html, flags=re.S):
        name = re.search(r'cc-clubrow-name">([^<]*)<', block).group(1).strip()
        count = int(re.search(r'cc-clubrow-count"[^>]*>(\d+)<', block).group(1))
        out.append((name, count, "Mine" in block))
    return out


def checked_values(html):
    return re.findall(r'name="club" value="(\d+)" checked', html)


def make_clubs(*names):
    clubs = {}
    for name in names:
        club, president = _approved_club(name)
        clubs[name] = (club, president)
    return clubs


# ---- multi-select ---------------------------------------------------------------------------


def test_two_clubs_can_be_selected_at_once(client):
    clubs = make_clubs("Alpha", "Beta", "Gamma")
    for name, (club, president) in clubs.items():
        post_event(club, president, f"{name} night")
    html = page(client, past="1", club=[clubs["Alpha"][0].pk, clubs["Gamma"][0].pk])
    assert "Alpha night" in html and "Gamma night" in html and "Beta night" not in html
    assert sorted(checked_values(club_filter(html))) == sorted(
        [str(clubs["Alpha"][0].pk), str(clubs["Gamma"][0].pk)]
    )


def test_a_single_club_param_from_an_old_link_still_works(client):
    clubs = make_clubs("Alpha", "Beta")
    for name, (club, president) in clubs.items():
        post_event(club, president, f"{name} night")
    html = page(client, past="1", club=clubs["Beta"][0].pk)
    assert "Beta night" in html and "Alpha night" not in html


@pytest.mark.parametrize("junk", [[""], ["abc"], ["", "x"], ["-3"], ["99999"]])
def test_blank_and_junk_club_values_are_ignored(client, junk):
    club, president = _approved_club("Alpha")
    post_event(club, president, "Alpha night")
    if junk == ["99999"]:
        assert "Alpha night" not in page(
            client, past="1", club=junk
        )  # a real number nobody has: no events
    else:
        assert "Alpha night" in page(client, past="1", club=junk)


def test_view_links_keep_every_selected_club(client):
    clubs = make_clubs("Alpha", "Beta")
    ids = [clubs["Alpha"][0].pk, clubs["Beta"][0].pk]
    for name, (club, president) in clubs.items():
        post_event(club, president, f"{name} night")
    html = page(client, view="month", club=ids)
    assert html.count(f"club={ids[0]}") >= 1 and html.count(f"club={ids[1]}") >= 1
    link = re.search(r'href="(\?view=list[^"]*)"', html).group(1)
    assert f"club={ids[0]}" in link and f"club={ids[1]}" in link


# ---- chips and clear ------------------------------------------------------------------------


def test_selected_clubs_are_chips_that_remove_one_club_and_keep_other_filters(client):
    clubs = make_clubs("Alpha", "Beta")
    a, b = clubs["Alpha"][0].pk, clubs["Beta"][0].pk
    for name, (club, president) in clubs.items():
        post_event(club, president, f"{name} night", event_type="study")
    html = club_filter(page(client, club=[a, b], type="study", q="night"))
    chips = re.findall(
        r'<a class="cc-chip cc-chip--removable" href="([^"]*)" aria-label="Remove ([^"]*) from',
        html,
    )
    assert [name for _, name in chips] == ["Alpha", "Beta"]
    remove_alpha = dict((name, href) for href, name in chips)["Alpha"].replace("&amp;", "&")
    assert f"club={a}" not in remove_alpha and f"club={b}" in remove_alpha
    assert "type=study" in remove_alpha and "q=night" in remove_alpha
    clear = (
        re.search(r'class="cc-clubfilter-clear" href="([^"]*)"', html)
        .group(1)
        .replace("&amp;", "&")
    )
    assert "club=" not in clear and "type=study" in clear


def test_no_selection_means_no_chips_and_no_clear_link(client):
    club, president = _approved_club("Alpha")
    post_event(club, president, "Alpha night")
    html = club_filter(page(client))
    assert "cc-chip--removable" not in html and "cc-clubfilter-clear" not in html


def test_clearing_with_only_the_club_param_goes_to_the_plain_path(client):
    club, president = _approved_club("Alpha")
    post_event(club, president, "Alpha night")
    html = club_filter(page(client, club=club.pk))
    assert 'class="cc-clubfilter-clear" href="/events/"' in html


# ---- Mine, counts and who is listed ---------------------------------------------------------


def test_my_clubs_come_first_tagged_mine_and_are_not_listed_twice(client):
    clubs = make_clubs("Alpha", "Beta", "Gamma")
    for name, (club, president) in clubs.items():
        post_event(club, president, f"{name} night")
    me = get_user_model().objects.create_user(username="me")
    for name in ("Gamma", "Beta"):
        club, president = clubs[name]
        add_member(actor=president, club=club, user=me, role=club.roles.get(title="Member"))
    client.force_login(me)
    html = club_filter(page(client, clubs="all"))
    assert [(n, mine) for n, _, mine in rows(html)] == [
        ("Beta", True),
        ("Gamma", True),
        ("Alpha", False),
    ]
    assert html.index("My clubs") < html.index("All clubs")


def test_a_signed_out_visitor_sees_no_mine_section(client):
    club, president = _approved_club("Alpha")
    post_event(club, president, "Alpha night")
    html = club_filter(page(client))
    assert "My clubs" not in html and "Mine" not in html and "Clubs with events" in html


def test_counts_are_this_months_visible_events_only(client):
    club, president = _approved_club("Alpha")
    post_event(club, president, "One")
    post_event(club, president, "Two", when=mid_month() + timedelta(hours=3))
    post_event(club, president, "Next month", when=mid_month(1))
    post_event(club, president, "Last month", when=mid_month(-1))
    post_event(club, president, "Secret", members_only=True)  # a stranger cannot see it
    assert rows(club_filter(page(client))) == [("Alpha", 2, False)]


def test_a_member_counts_the_members_only_events_and_sees_a_club_with_none_this_month(client):
    clubs = make_clubs("Alpha", "Quiet")
    alpha, president = clubs["Alpha"]
    quiet, quiet_president = clubs["Quiet"]
    post_event(alpha, president, "Members night", members_only=True)
    me = get_user_model().objects.create_user(username="me")
    add_member(actor=president, club=alpha, user=me, role=alpha.roles.get(title="Member"))
    add_member(actor=quiet_president, club=quiet, user=me, role=quiet.roles.get(title="Member"))
    client.force_login(me)
    assert rows(club_filter(page(client, clubs="all"))) == [("Alpha", 1, True), ("Quiet", 0, True)]


def test_a_club_whose_events_the_viewer_cannot_see_is_not_listed(client):
    club, president = _approved_club("Hidden")
    post_event(club, president, "Secret", members_only=True)
    html = club_filter(page(client))
    assert rows(html) == [] and "No club has an event you can see yet." in html


def test_with_no_clubs_at_all_the_card_says_so(client):
    assert "No club has an event you can see yet." in club_filter(page(client))


def test_thirty_one_clubs_are_one_fixed_height_list(client):
    for number in range(31):
        club, president = _approved_club(f"Club {number:02}")
        post_event(club, president, f"Event {number}")
    html = club_filter(page(client))
    assert len(rows(html)) == 31 and "31 clubs" in html
    css = (STATIC / "css/site.css").read_text()
    block = css[css.index(".cc-clubfilter-list {") :][:200]
    assert "max-height: 16rem" in block and "overflow-y: auto" in block


def test_the_old_labels_and_the_resources_wording(client):
    club, president = _approved_club("Alpha")
    post_event(club, president, "Alpha night")
    html = page(client)
    assert "Show 0 more" not in html and "Explore" not in club_filter(html)


# ---- the script -----------------------------------------------------------------------------


def test_the_script_keeps_its_contract():
    source = (STATIC / "resources/events-club-filter.js").read_text()
    for needle in (
        "max-width: 759px",
        '"Escape"',
        "aria-modal",
        "aria-expanded",
        "checked",
        "data-club-none",
    ):
        assert needle in source
    assert "innerHTML" not in source
    html = (Path(settings.BASE_DIR) / "resources/templates/resources/events.html").read_text()
    assert "events-club-filter.js" in html

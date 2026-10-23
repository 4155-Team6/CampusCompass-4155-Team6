"""Phase 20k5: the Post event page and the event form polished toward docs/redesign/Post-Event.dc.html:
breadcrumb, club rows with an avatar and a real subtitle, no picker for one club, event-type chips and
Members only as a switch. The field names, posted values and the server-side club check are unchanged.
"""

import re
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from resources.models import ClubMembership, Event
from resources.test_phase20k_event_pick import event_data, join, make_club

pytestmark = pytest.mark.django_db
User = get_user_model()
ROOT = Path(settings.BASE_DIR)


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def user(client):
    person = User.objects.create_user("organizer", password="pw")
    client.force_login(person)
    return person


def page(client, url="event_create_pick", args=None, **params):
    response = client.get(reverse(url, args=args or []), params)
    assert response.status_code == 200
    return response.content.decode()


def crumbs(html):
    start = html.index('<nav class="cc-crumbs"')
    return re.findall(r"<li>(?:<a [^>]*>)?([^<]+)", html[start : html.index("</nav>", start)])


def rows(html):
    block = html.split('id="club-pick-list"')[1].split("</ul>")[0]
    return re.findall(
        r'cc-pick-logo cc-pick-logo--\w+" aria-hidden="true">([^<]+)</span>\s*'
        r'<span class="cc-pick-text"><span class="cc-pick-name">([^<]+)</span>'
        r'<span class="cc-pick-sub">([^<]+)</span></span>\s*'
        r'<span class="cc-pick-role">([^<]+)</span>',
        block,
    )


# ---- breadcrumb ---------------------------------------------------------------------------------


def test_the_post_page_has_an_events_breadcrumb(client, user):
    join(user, make_club("Chess"))
    assert crumbs(page(client)) == ["Events", "Post an event"]


def test_the_club_url_page_has_a_clubs_breadcrumb(client, user):
    club = make_club("Chess")
    join(user, club)
    assert crumbs(page(client, "event_create", [club.pk])) == ["Clubs", "Chess", "Post an event"]


def test_the_edit_page_has_a_breadcrumb_back_to_the_event(client, user):
    club = make_club("Chess")
    join(user, club)
    now = timezone.now()
    event = Event.objects.create(
        club=club, created_by=user, title="Open mic", start_time=now, end_time=now
    )
    assert crumbs(page(client, "event_edit", [event.pk])) == ["Events", "Open mic", "Edit"]


def test_the_no_club_explanation_has_the_breadcrumb_too(client, user):
    assert crumbs(page(client)) == ["Events", "Post an event"]


# ---- club rows ----------------------------------------------------------------------------------


def test_each_row_has_an_avatar_a_name_a_real_subtitle_and_the_role(client, user):
    first, second = make_club("Debate & Discourse Society"), make_club("Chess")
    first.category, second.category = "academic", "social"
    first.save()
    second.save()
    join(user, first, "Officer")
    join(user, second)
    for number in range(4):  # members that count: active ones only
        ClubMembership.objects.create(
            user=User.objects.create_user(f"m{number}"), club=first, status="active"
        )
    ClubMembership.objects.create(
        user=User.objects.create_user("asker"), club=first, status="requested"
    )
    assert rows(page(client)) == [
        ("C", "Chess", "Social · 1 member", "President"),
        ("DD", "Debate &amp; Discourse Society", "Academic · 5 members", "Officer"),
    ]


def test_the_subtitle_counts_only_active_members_and_says_member_in_the_singular(client, user):
    a, b = make_club("Alpha"), make_club("Beta")
    join(user, a)
    join(user, b)
    ClubMembership.objects.create(user=User.objects.create_user("gone"), club=b, status="removed")
    subtitles = {r[1]: r[2] for r in rows(page(client))}
    assert subtitles["Alpha"].endswith("· 1 member") and subtitles["Beta"].endswith("· 1 member")


def test_the_avatar_tone_is_one_of_the_five_and_each_row_has_one(client, user):
    for name in ("Alpha", "Beta", "Gamma"):
        join(user, make_club(name))
    html = page(client)
    tones = re.findall(r"cc-pick-logo cc-pick-logo--(\w+)\"", html)
    assert len(tones) == 3 and set(tones) <= {"acc", "quiet", "rest", "food", "mute"}


def test_the_search_box_still_only_appears_above_four_clubs(client, user):
    for number in range(4):
        join(user, make_club(f"Club {number}"))
    assert "data-pick-search" not in page(client)
    join(user, make_club("Club 4"))
    html = page(client)
    assert "data-pick-search" in html and "5 clubs. Scroll for more." in html


def test_a_club_from_the_club_page_is_still_preselected_among_several(client, user):
    first, second = make_club("Alpha"), make_club("Beta")
    join(user, first)
    join(user, second)
    html = page(client, club=second.pk)
    assert re.search(rf'id="club-{second.pk}"[^>]*checked', html)


# ---- one club -------------------------------------------------------------------------------------


def test_one_club_shows_a_read_only_row_not_a_picker(client, user):
    club = make_club("Chess")
    join(user, club, "Officer")
    html = page(client)
    one = html.split('class="cc-pick-one"')[1][:900]
    assert "cc-pick-row--static" in one and ">Chess<" in one and ">Officer<" in one
    assert "data-pick-search" not in html and 'id="club-pick-list"' not in html


def test_posting_with_one_club_works_from_the_hidden_field(client, user):
    club = make_club("Chess")
    join(user, club)
    response = client.post(reverse("event_create_pick"), event_data(club))
    assert response.status_code == 302
    assert Event.objects.get(title="Open mic").club == club


def test_a_hand_made_post_with_one_club_and_another_clubs_id_is_still_refused(client, user):
    join(user, make_club("Mine"))
    other = make_club("Not mine")
    assert client.post(reverse("event_create_pick"), event_data(other)).status_code == 403
    assert not Event.objects.exists()


def test_a_failed_post_with_one_club_keeps_the_fixed_club(client, user):
    club = make_club("Chess")
    join(user, club)
    response = client.post(reverse("event_create_pick"), event_data(club, title=""))
    html = response.content.decode()
    assert response.status_code == 200
    assert f'<input type="hidden" name="club" value="{club.pk}">' in html


# ---- event type chips -----------------------------------------------------------------------------


def test_the_type_is_radio_chips_with_every_choice_and_other_checked(client, user):
    club = make_club("Chess")
    join(user, club)
    html = page(client)
    chips = html[
        html.index('class="cc-typechips"') : html.index(
            "</fieldset>", html.index('class="cc-typechips"')
        )
    ]
    values = re.findall(r'<input type="radio" name="event_type" value="(\w+)"', chips)
    assert values == [value for value, _ in Event.EventType.choices]
    assert re.search(r'value="other"[^>]*checked', chips) and chips.count("checked") == 1
    assert '<select name="event_type"' not in html


def test_the_saved_type_is_the_checked_chip_when_editing(client, user):
    club = make_club("Chess")
    join(user, club)
    now = timezone.now()
    event = Event.objects.create(
        club=club, created_by=user, title="Dinner", event_type="food", start_time=now, end_time=now
    )
    html = page(client, "event_edit", [event.pk])
    assert re.search(r'value="food"[^>]*checked', html) and not re.search(
        r'value="other"[^>]*checked', html
    )


@pytest.mark.parametrize("value", [value for value, _ in Event.EventType.choices])
def test_each_chip_posts_its_value(client, user, value):
    club = make_club("Chess")
    join(user, club)
    response = client.post(reverse("event_create_pick"), event_data(club, event_type=value))
    assert response.status_code == 302
    assert Event.objects.get(title="Open mic").event_type == value


def test_an_unknown_type_is_still_refused(client, user):
    club = make_club("Chess")
    join(user, club)
    response = client.post(reverse("event_create_pick"), event_data(club, event_type="rodeo"))
    assert response.status_code == 200 and not Event.objects.exists()


# ---- the switch -----------------------------------------------------------------------------------


def test_members_only_is_a_switch_inside_its_label_with_the_same_field_name(client, user):
    club = make_club("Chess")
    join(user, club)
    html = page(client)
    row = html[
        html.index('class="cc-switchrow"') : html.index(
            "</label>", html.index('class="cc-switchrow"')
        )
    ]
    assert re.search(
        r'<input type="checkbox" name="members_only" role="switch" id="id_members_only"', row
    )
    assert "Members only" in row and "Only people who joined the club can see and register." in row


@pytest.mark.parametrize("on", [True, False])
def test_the_switch_posts_members_only_or_not(client, user, on):
    club = make_club("Chess")
    join(user, club)
    extra = {"members_only": "on"} if on else {}
    assert client.post(reverse("event_create_pick"), event_data(club, **extra)).status_code == 302
    assert Event.objects.get(title="Open mic").members_only is on


def test_a_saved_members_only_event_shows_the_switch_on(client, user):
    club = make_club("Chess")
    join(user, club)
    now = timezone.now()
    event = Event.objects.create(
        club=club,
        created_by=user,
        title="Insiders",
        members_only=True,
        start_time=now,
        end_time=now,
    )
    html = page(client, "event_edit", [event.pk])
    assert re.search(r'name="members_only" role="switch" id="id_members_only"[^>]*checked', html)


# ---- no JavaScript, the other pages and the cards that are not built -------------------------------


def test_the_plain_form_has_every_field_a_valid_post_needs(client, user):
    club = make_club("Chess")
    join(user, club)
    html = page(client)
    form = html[html.index('<form method="post"') : html.index("</form>")]
    names = set(re.findall(r'<(?:input|textarea|select)[^>]*name="(\w+)"', form))
    assert {
        "club",
        "title",
        "description",
        "event_type",
        "building",
        "location_detail",
        "start_time",
        "end_time",
        "capacity",
        "waitlist_cap",
        "members_only",
        "csrfmiddlewaretoken",
    } <= names
    assert "<script" not in form


def test_the_club_url_form_has_the_chips_and_the_switch_too(client, user):
    club = make_club("Chess")
    join(user, club)
    html = page(client, "event_create", [club.pk])
    assert 'class="cc-typechips"' in html and 'role="switch"' in html


def test_the_live_preview_and_good_to_know_cards_are_not_built(client, user):
    join(user, make_club("Chess"))
    html = page(client)
    assert "Good to know" not in html and 'aria-label="Preview"' not in html


def test_the_stylesheet_uses_tokens_and_44px_targets():
    css = (ROOT / "static/css/event-pick.css").read_text()
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", css)
    for selector in (".cc-form .cc-typechip {", ".cc-form .cc-switchrow {"):
        assert "min-height" in css[css.index(selector) :][:400], selector
    assert "prefers-reduced-motion" in css

"""The ?q= search on My events, My clubs, Friends, Saved and Notifications (task 9). Each one runs on
the server, keeps the page's other filters in its links, and says "No matches" instead of a blank.
"""

from datetime import timedelta
from decimal import Decimal
from itertools import count

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from resources.list_search import clean_query, matches, words_filter
from resources.models import (
    Building,
    Club,
    ClubMembership,
    Event,
    Favorite,
    Friendship,
    Notification,
    Resource,
)

pytestmark = pytest.mark.django_db
User = get_user_model()
_counter = count(1)


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def me(client):
    user = User.objects.create_user("me", password="pw")
    client.force_login(user)
    return user


def get(client, name, **params):
    response = client.get(reverse(name), params)
    assert response.status_code == 200
    return response.content.decode()


# --- the shared rules ------------------------------------------------------------------------------


def test_a_search_is_trimmed_collapsed_and_capped():
    assert clean_query("  robotics   night ") == "robotics night"
    assert clean_query(None) == "" and clean_query("x" * 500) == "x" * 100


def test_every_word_must_match_somewhere_in_any_order_and_any_case():
    assert matches("night ROBOTICS", "Robotics build night", None)
    assert matches("atkins lobby", "Lobby seating", "Atkins Library")
    assert not matches("robotics chess", "Robotics build night")
    assert matches("", "anything")


def test_words_filter_keeps_rows_with_every_word_in_some_field():
    Club.objects.create(name="Chess Club", description="Casual play", status="approved")
    Club.objects.create(name="Chess Society", description="Ladder", status="approved")
    found = Club.objects.filter(words_filter("chess casual", "name", "description"))
    assert [club.name for club in found] == ["Chess Club"]
    assert Club.objects.filter(words_filter("", "name")).count() == 2


# --- My events -------------------------------------------------------------------------------------


def hosted(user, title, *, club=None, days=2, **fields):
    start = timezone.now() + timedelta(days=days)
    return Event.objects.create(
        title=title,
        club=club,
        created_by=user,
        start_time=start,
        end_time=start + timedelta(hours=1),
        **fields,
    )


def titles(html):
    return [t for t in ("Robotics night", "Chess night", "Study MATH") if t in html]


def test_my_events_searches_title_club_and_place(client, me):
    club = Club.objects.create(name="Charlotte Robotics", status="approved")
    hosted(me, "Robotics night", club=club, location_detail="Woodward 130")
    hosted(me, "Chess night", location_detail="Student Union")
    assert titles(get(client, "my_events", q="robotics")) == ["Robotics night"]
    assert titles(get(client, "my_events", q="union")) == ["Chess night"]
    assert titles(get(client, "my_events", q="woodward night")) == ["Robotics night"]
    assert titles(get(client, "my_events")) == ["Robotics night", "Chess night"]


def test_my_events_counts_and_tab_links_follow_the_search(client, me):
    hosted(me, "Robotics night")
    hosted(me, "Chess night")
    html = get(client, "my_events", q="chess")
    assert 'href="?tab=hosting&amp;q=chess"' in html and 'href="?tab=past&amp;q=chess"' in html
    assert 'cc-pill--acc">1</span>' in html  # the Upcoming count is the matches, not both events
    assert 'value="chess"' in html and 'name="tab" value="upcoming"' in html


def test_my_events_search_keeps_the_tab_it_is_on(client, me):
    hosted(me, "Robotics night")
    start = timezone.now() - timedelta(days=3)
    Event.objects.create(
        title="Robotics workshop",
        created_by=me,
        start_time=start,
        end_time=start + timedelta(hours=1),
    )
    html = get(client, "my_events", tab="past", q="robotics")
    assert "Robotics workshop" in html and "Robotics night" not in html


def test_my_events_says_no_matches_and_offers_to_clear(client, me):
    hosted(me, "Robotics night")
    html = get(client, "my_events", q="zzz")
    assert 'No matches for "zzz"' in html and "Clear the search" in html
    assert "You haven't registered for anything yet" not in html  # they do have events


def test_a_new_account_still_sees_the_first_time_message_not_no_matches(client, me):
    assert "You haven't registered for anything yet" in get(client, "my_events", q="zzz")


# --- My clubs --------------------------------------------------------------------------------------


def join(user, name, status="active"):
    club = Club.objects.create(name=name, status="approved")
    ClubMembership.objects.create(user=user, club=club, status=status)
    return club


def test_my_clubs_searches_by_name_and_chip_counts_follow(client, me):
    join(me, "Charlotte Robotics")
    join(me, "Chess Club")
    join(me, "Chess Society", status="requested")
    html = get(client, "my_clubs", q="chess")
    assert "Chess Club" in html and "Charlotte Robotics" not in html
    assert 'All <span class="cc-myclubs-count">2</span>' in html  # not 3: Robotics is searched out
    assert 'Pending <span class="cc-myclubs-count">1</span>' in html
    assert "filter=pending&amp;q=chess" in html


def test_my_clubs_search_and_filter_work_together(client, me):
    join(me, "Chess Club")
    join(me, "Chess Society", status="requested")
    html = get(client, "my_clubs", q="chess", filter="pending")
    assert "Chess Society" in html and "Chess Club" not in html
    assert 'name="filter" value="pending"' in html


def test_my_clubs_paging_keeps_the_search(client, me):
    for number in range(15):
        join(me, f"Chess {number:02d}")
    join(me, "Robotics")
    html = get(client, "my_clubs", q="chess")
    assert "Page 1 of 2" in html and "q=chess&amp;page=2" in html or "page=2&amp;q=chess" in html


def test_my_clubs_no_matches_is_not_the_no_clubs_message(client, me):
    join(me, "Chess Club")
    html = get(client, "my_clubs", q="zzz")
    assert 'No matches for "zzz"' in html and "You're not in any clubs yet" not in html


# --- Friends ---------------------------------------------------------------------------------------


def befriend(user, username, **fields):
    other = User.objects.create_user(username, **fields)
    Friendship.objects.create(requester=user, addressee=other, status=Friendship.Status.ACCEPTED)
    return other


def test_friends_search_matches_name_or_username(client, me):
    befriend(me, "mcole", first_name="Marcus", last_name="Cole")
    befriend(me, "tre", first_name="Tre", last_name="Jackson")
    html = get(client, "friends", f="marcus")
    assert "<strong>mcole</strong>" in html and "<strong>tre</strong>" not in html
    html = get(client, "friends", f="jackson")
    assert "<strong>tre</strong>" in html and "<strong>mcole</strong>" not in html
    html = get(client, "friends", f="tre")
    assert "<strong>tre</strong>" in html


def test_friends_search_and_find_students_keep_each_other(client, me):
    befriend(me, "mcole")
    html = get(client, "friends", f="mc", q="someone")
    assert 'name="q" value="someone"' in html  # the friends form carries the student search
    assert 'name="f" value="mc"' in html  # and the student form carries the friends search


def test_friends_search_with_no_match_says_so(client, me):
    befriend(me, "mcole")
    html = get(client, "friends", f="zzz")
    assert 'No friends match "zzz"' in html and "Everyone is studying" not in html


def test_the_friends_search_box_only_shows_when_there_are_friends(client, me):
    assert 'name="f"' not in get(client, "friends")


# --- Saved -----------------------------------------------------------------------------------------


def saved(user, obj):
    kind = "building" if isinstance(obj, Building) else "resource"
    Favorite.objects.create(user=user, target_type=kind, target_id=obj.pk)


def place(name, building=None):
    if building is None:
        return Building.objects.create(
            name=name,
            campus_number=str(next(_counter)).zfill(4),
            latitude=Decimal("35.3"),
            longitude=Decimal("-80.7"),
            building_type="academic",
        )
    return Resource.objects.create(
        name=name, building=building, latitude=Decimal("35.3"), longitude=Decimal("-80.7")
    )


def test_saved_searches_names_and_the_building_a_place_is_in(client, me):
    atkins = place("Atkins Library")
    woodward = place("Woodward Hall")
    saved(me, atkins)
    saved(me, woodward)
    saved(me, place("Silent zone", building=atkins))
    html = get(client, "saved", q="atkins")
    assert "Atkins Library" in html and "Silent zone" in html and "Woodward Hall" not in html
    html = get(client, "saved", q="silent")
    assert "Silent zone" in html and "Woodward Hall" not in html


def test_saved_counts_and_links_follow_the_search_and_keep_the_sort(client, me):
    atkins = place("Atkins Library")
    saved(me, atkins)
    saved(me, place("Silent zone", building=atkins))
    saved(me, place("Woodward Hall"))
    html = get(client, "saved", q="atkins", sort="name")
    assert (
        "All <em>2</em>" in html and "Buildings <em>1</em>" in html and "Places <em>1</em>" in html
    )
    assert "type=buildings&amp;sort=name&amp;q=atkins" in html
    assert 'name="sort" value="name"' in html


def test_saved_search_with_no_match_is_not_the_nothing_saved_message(client, me):
    saved(me, place("Atkins Library"))
    html = get(client, "saved", q="zzz")
    assert 'No matches for "zzz"' in html and "Star more places" not in html


# --- Notifications ---------------------------------------------------------------------------------


def note(user, kind, message, hours_ago=1):
    n = Notification.objects.create(user=user, type=kind, message=message)
    Notification.objects.filter(pk=n.pk).update(
        created_at=timezone.now() - timedelta(hours=hours_ago)
    )
    return n


def test_notifications_search_the_message_text(client, me):
    note(me, "waitlist", "You moved off the waitlist for Chess night.")
    note(me, "event_cancelled", "Robotics night was cancelled.")
    html = get(client, "notifications", q="chess")
    assert "Chess night" in html and "Robotics night" not in html
    assert "robotics cancelled" and "Robotics night" in get(
        client, "notifications", q="robotics cancelled"
    )


def test_notifications_search_and_filter_work_together_and_links_keep_the_search(client, me):
    note(me, "waitlist", "Chess night seat opened.")
    note(me, "club_approved", "Chess Club was approved.")
    html = get(client, "notifications", q="chess", filter="clubs")
    assert "Chess Club was approved" in html and "seat opened" not in html
    assert 'href="?filter=events&amp;q=chess"' in html


def test_load_older_keeps_the_search(client, me):
    for number in range(25):
        note(me, "waitlist", f"Chess update {number}", hours_ago=number + 1)
    note(me, "waitlist", "Robotics update")
    html = get(client, "notifications", q="chess")
    assert "Robotics update" not in html and "q=chess&amp;before=" in html


def test_notifications_no_matches_says_so(client, me):
    note(me, "waitlist", "Chess night seat opened.")
    html = get(client, "notifications", q="zzz")
    assert 'No matches for "zzz"' in html and "Clear the search" in html


def test_the_tips_tab_has_no_search_box_and_a_quiet_inbox_has_none_either(client, me):
    assert 'name="q"' not in get(client, "notifications")
    note(me, "waitlist", "Chess night seat opened.")
    assert 'name="q"' in get(client, "notifications")
    assert 'name="q"' not in get(client, "notifications", filter="tips")

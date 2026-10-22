"""Phase 19f C: the Notifications page, a filter rail with counts, new rows, Today and Earlier."""

import re
from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from resources.models import Building, Favorite, Notification, NotificationState, Resource, Tip
from resources.notifications import category_of, unread_updates_count
from resources.templatetags.notification_extras import unread_notification_count

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def make_user(name="reader"):
    return get_user_model().objects.create_user(username=name, password="pw")


def note(user, kind, message, *, hours_ago=1, link=""):
    n = Notification.objects.create(user=user, type=kind, message=message, link_url=link)
    Notification.objects.filter(pk=n.pk).update(
        created_at=timezone.now() - timedelta(hours=hours_ago)
    )
    return n


def seen(user, hours_ago):
    NotificationState.objects.update_or_create(
        user=user, defaults={"notifications_seen_at": timezone.now() - timedelta(hours=hours_ago)}
    )


@pytest.fixture
def user(client):
    account = make_user()
    client.force_login(account)
    return account


def get(client, **params):
    return client.get(reverse("notifications"), params).content.decode()


def rail(content):
    return content[content.index('aria-label="Filter notifications"') : content.index("</aside>")]


# --- the rail ----------------------------------------------------------------------------


def test_the_rail_lists_all_events_clubs_study_groups_and_tips_as_links_with_counts(client, user):
    note(user, "waitlist", "event one")
    note(user, "event_cancelled", "event two")
    note(user, "club_approved", "club one")
    content = get(client)
    items = re.findall(
        r'<a class="cc-rail-link" href="([^"]*)"( aria-current="page")?>.*?<span>([^<]+)</span>\s*<em[^>]*>([^<]+)</em>',
        rail(content),
        re.S,
    )
    assert [(label, href) for href, _, label, _ in items] == [
        ("All", "/notifications/"),
        ("Events", "?filter=events"),
        ("Clubs", "?filter=clubs"),
        ("Study groups", "?filter=study"),
        ("Tips", "?filter=tips"),
    ]
    counts = {label: count for _, _, label, count in items}
    assert counts == {"All": "3 new", "Events": "2", "Clubs": "1", "Study groups": "0", "Tips": "0"}
    assert items[0][1] == ' aria-current="page"'


def test_each_filter_shows_only_its_own_updates(client, user):
    note(user, "waitlist", "WAITLIST-ROW")
    note(user, "club", "CLUB-ROW")
    note(user, "session_invite", "STUDY-ROW")
    note(user, "friend", "FRIEND-ROW")
    note(user, "report", "REPORT-ROW")
    everything = get(client)
    for text in ("WAITLIST-ROW", "CLUB-ROW", "STUDY-ROW", "FRIEND-ROW", "REPORT-ROW"):
        assert text in everything
    assert "WAITLIST-ROW" in get(client, filter="events") and "CLUB-ROW" not in get(
        client, filter="events"
    )
    clubs = get(client, filter="clubs")
    assert "CLUB-ROW" in clubs and "WAITLIST-ROW" not in clubs
    study = get(client, filter="study")
    assert "STUDY-ROW" in study and "FRIEND-ROW" in study and "REPORT-ROW" not in study
    assert 'href="?filter=study" aria-current="page"' in study


def test_an_unknown_filter_is_all(client, user):
    note(user, "waitlist", "SOME-ROW")
    assert "SOME-ROW" in get(client, filter="bananas")


def test_an_empty_filter_says_so(client, user):
    assert "Nothing here yet." in get(client)
    assert "Nothing in Clubs yet." in get(client, filter="clubs")


def test_category_of_ignores_case_and_padding_and_leaves_other_types_out():
    assert category_of(" Waitlist ") == "events"
    assert category_of("session_reminder") == "study"
    assert category_of("president_nominated") == "clubs"
    assert category_of("report") == "" and category_of("tip") == ""


# --- new rows, groups, mark all as read ------------------------------------------------------


def test_rows_since_the_last_visit_are_tinted_with_a_dot_and_older_ones_are_not(client, user):
    seen(user, hours_ago=5)
    note(user, "waitlist", "FRESH-ROW", hours_ago=1)
    note(user, "waitlist", "STALE-ROW", hours_ago=9)
    content = get(client)
    fresh = content[content.index("FRESH-ROW") - 700 : content.index("FRESH-ROW") + 700]
    assert "cc-nrow cc-nrow--new" in fresh and 'class="cc-dot"' in fresh
    stale = content[content.index("STALE-ROW") - 400 : content.index("STALE-ROW") + 400]
    assert "cc-nrow--new" not in stale.split("FRESH-ROW")[-1]
    assert content.count("cc-nrow--new") == 1 and content.count('class="cc-dot"') == 1


def test_the_first_visit_counts_everything_as_new_then_the_next_does_not(client, user):
    note(user, "waitlist", "ROW")
    assert get(client).count("cc-nrow--new") == 1
    assert get(client).count("cc-nrow--new") == 0
    assert NotificationState.objects.get(user=user).notifications_seen_at is not None


def test_rows_are_grouped_today_then_earlier(client, user):
    note(user, "waitlist", "TODAY-ROW", hours_ago=0)
    note(user, "waitlist", "OLD-ROW", hours_ago=72)
    content = get(client)
    assert (
        content.index(">Today<")
        < content.index("TODAY-ROW")
        < content.index(">Earlier<")
        < content.index("OLD-ROW")
    )
    only_old = get(client, before=Notification.objects.get(message="TODAY-ROW").pk)
    assert ">Today<" not in only_old and ">Earlier<" in only_old


def test_mark_all_as_read_is_a_post_that_clears_the_badge_and_keeps_the_filter(client, user):
    note(user, "waitlist", "ROW", hours_ago=1)
    seen(user, hours_ago=10)
    assert unread_notification_count(user) == 1
    page = get(client, filter="events")
    form = page[page.index('<form method="post" action="/notifications/read/"') :][:600]
    assert f'action="{reverse("notifications_mark_read")}"' in form
    assert 'name="filter" value="events"' in form and "csrfmiddlewaretoken" in form
    seen(user, hours_ago=10)  # (opening the page above already reset it)
    response = client.post(reverse("notifications_mark_read"), {"filter": "events"})
    assert response.status_code == 302 and response["Location"] == "/notifications/?filter=events"
    assert unread_notification_count(user) == 0
    assert client.get(reverse("notifications_mark_read")).status_code == 405


def test_mark_all_as_read_needs_sign_in_and_ignores_a_bad_filter(client):
    assert client.post(reverse("notifications_mark_read")).status_code == 302
    account = make_user("other")
    client.force_login(account)
    response = client.post(reverse("notifications_mark_read"), {"filter": "https://evil.example"})
    assert response["Location"] == "/notifications/"


def test_the_button_is_not_offered_when_there_is_nothing_to_mark(client, user):
    assert "Mark all as read" not in get(client)
    note(user, "waitlist", "ROW")
    assert "Mark all as read" in get(client)


def test_opening_the_page_still_resets_seen_at_and_head_does_not(client, user):
    note(user, "waitlist", "ROW")
    client.head(reverse("notifications"))
    assert not NotificationState.objects.filter(user=user).exists()
    client.get(reverse("notifications"))
    assert unread_updates_count(user) == 0


def test_older_pages_keep_the_filter(client, user):
    for index in range(25):
        note(user, "waitlist", f"event-{index:02d}", hours_ago=index + 1)
    note(user, "club", "CLUB-ROW")
    first = get(client, filter="events")
    assert first.count("event-") == 20 and "CLUB-ROW" not in first
    assert re.search(r'href="\?filter=events&amp;before=\d+">Load older', first)
    last = Notification.objects.filter(type="waitlist").order_by("-created_at", "-id")[19]
    older = get(client, filter="events", before=last.pk)
    assert older.count("event-") == 5 and "That's everything." in older


def test_a_notification_link_is_only_ever_a_same_site_path(client, user):
    note(user, "waitlist", "SAFE", link="/events/1/")
    note(user, "waitlist", "SHOUT", link="javascript:alert(1)")
    note(user, "waitlist", "<b>BOLD</b>")
    content = get(client)
    assert 'href="/events/1/">Open</a>' in content
    assert "javascript:alert" not in content
    assert "&lt;b&gt;BOLD&lt;/b&gt;" in content


# --- tips: separate from updates and the bell ----------------------------------------------------


def make_place():
    building = Building.objects.create(
        name="Atkins",
        campus_number="0004",
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
        building_type="academic",
    )
    resource = Resource.objects.create(
        name="Lounge", building=building, latitude=Decimal("35.3"), longitude=Decimal("-80.7")
    )
    return building, resource


def test_tips_never_appear_in_all_and_never_count_toward_the_bell(client, user):
    building, resource = make_place()
    Favorite.objects.create(user=user, target_type="building", target_id=building.pk)
    Tip.objects.create(
        user=make_user("author"), building=building, tip_type="heads_up", text="TIP-ON-SAVED"
    )
    note(user, "tip", "TIP-NOTIFICATION-ROW")
    note(user, "TIP", "TIP-NOTIFICATION-ROW-2")
    note(user, "waitlist", "UPDATE-ROW")
    assert (
        unread_notification_count(user) == 2 - 1
    )  # waitlist only: the two tip rows are not Updates
    for params in ({}, {"filter": "events"}, {"filter": "clubs"}, {"filter": "study"}):
        content = get(client, **params)
        assert "TIP-ON-SAVED" not in content and "TIP-NOTIFICATION-ROW" not in content
    assert "Tips never count toward the bell." in get(client)


def test_the_tips_filter_lists_active_tips_on_saved_places_only(client, user):
    building, resource = make_place()
    other = Building.objects.create(
        name="Elsewhere",
        campus_number="0099",
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
        building_type="academic",
    )
    Favorite.objects.create(user=user, target_type="building", target_id=building.pk)
    Favorite.objects.create(user=user, target_type="resource", target_id=resource.pk)
    author = make_user("author")
    Tip.objects.create(user=author, building=building, tip_type="heads_up", text="ON-BUILDING")
    Tip.objects.create(
        user=author,
        resource=resource,
        tip_type="availability",
        availability_signal="empty",
        text="ON-RESOURCE",
    )
    Tip.objects.create(user=author, building=other, tip_type="issue", text="NOT-SAVED")
    Tip.objects.create(
        user=author,
        building=building,
        tip_type="issue",
        text="EXPIRED",
        expires_at=timezone.now() - timedelta(hours=1),
    )
    Tip.objects.create(
        user=author, building=building, tip_type="issue", text="RESOLVED-ONE", status="resolved"
    )
    content = get(client, filter="tips")
    assert "ON-BUILDING" in content and "ON-RESOURCE" in content
    for hidden in ("NOT-SAVED", "EXPIRED", "RESOLVED-ONE"):
        assert hidden not in content
    assert f'href="/buildings/{building.pk}/#tips"' in content
    assert re.search(r"Tips</span>\s*<em[^>]*>2</em>", get(client))  # the rail count
    assert (
        "author" not in content.lower().split("tips on your saved places")[1].split("</section>")[0]
    )
    assert 'href="?filter=tips" aria-current="page"' in content
    assert "Mark all as read" not in content


def test_the_tips_filter_with_no_saved_places_says_so_and_links_to_saved(client, user):
    content = get(client, filter="tips")
    assert "No active tips on your saved places" in content
    assert f'href="{reverse("saved")}">See saved places</a>' in content


def test_the_tips_list_is_capped_and_queries_stay_constant(client, user):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    building, _ = make_place()
    Favorite.objects.create(user=user, target_type="building", target_id=building.pk)
    author = make_user("author")
    Tip.objects.create(user=author, building=building, tip_type="heads_up", text="first")
    get(client, filter="tips")
    with CaptureQueriesContext(connection) as few:
        get(client, filter="tips")
    for index in range(30):  # one author each: tips are rate-limited per user
        Tip.objects.create(
            user=make_user(f"author{index}"),
            building=building,
            tip_type="heads_up",
            text=f"tip {index}",
        )
    with CaptureQueriesContext(connection) as many:
        content = get(client, filter="tips")
    assert len(many) == len(few)
    assert "Showing the newest 20 of 31." in content


def test_the_page_requires_sign_in_and_posts_to_it_are_refused(client):
    response = client.get(reverse("notifications"))
    assert response.status_code == 302 and response["Location"].startswith("/accounts/login/")
    client.force_login(make_user("someone"))
    assert client.post(reverse("notifications")).status_code == 405


def test_rail_counts_are_what_is_new_not_what_exists(client, user):
    seen(user, hours_ago=5)
    note(user, "waitlist", "new event", hours_ago=1)
    note(user, "waitlist", "old event one", hours_ago=9)
    note(user, "waitlist", "old event two", hours_ago=10)
    content = rail(get(client))
    assert re.search(r"Events</span>\s*<em[^>]*>1</em>", content)
    assert re.search(r"All</span>\s*<em[^>]*>1 new</em>", content)


def test_only_the_tips_filter_reads_tip_rows(client, user):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    building, _ = make_place()
    Favorite.objects.create(user=user, target_type="building", target_id=building.pk)
    Tip.objects.create(user=make_user("author"), building=building, tip_type="heads_up", text="x")
    with CaptureQueriesContext(connection) as queries:
        get(client)
    tip_reads = [q["sql"] for q in queries if 'FROM "resources_tip"' in q["sql"]]
    assert tip_reads and all("ORDER BY" not in sql for sql in tip_reads)  # only the count


def test_icons_in_the_row_tiles_are_drawn_as_strokes_not_black_fills():
    """Found in the browser: the nav icons carry no class, so inside a tile they drew as solid
    black shapes (unreadable in dark mode)."""
    from pathlib import Path

    from django.conf import settings

    css = (Path(settings.BASE_DIR) / "static" / "css" / "account-pages.css").read_text("utf-8")
    block = css[css.index(".cc-pi-tile svg {") :][:300]
    assert "fill: none;" in block and "stroke: currentColor;" in block

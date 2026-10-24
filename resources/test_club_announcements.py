"""Members-only announcements: edit ("edited"), delete, pin (at most three), search, the All /
Pinned / Reported filter, pages, the member's report flag, and the Manage announcements page
(docs/redesign/Announcements-Manage.dc.html, Club-Public-View.dc.html)."""

from datetime import timedelta
from itertools import count

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from resources import announcements as ann
from resources.clubs import seed_default_roles
from resources.models import Club, ClubAnnouncement, ClubMembership, Notification, Report

pytestmark = pytest.mark.django_db
User = get_user_model()
_counter = count(1)


def make_club(status=Club.Status.APPROVED):
    """A club with a president, an officer (may post announcements), a member, a pending
    requester and an outsider. Tests sign in with force_login."""
    club = Club.objects.create(name=f"Robotics {next(_counter)}", status=status)
    seed_default_roles(club)
    people = {}
    for key, rank, state in (
        ("president", 1, ClubMembership.Status.ACTIVE),
        ("officer", 3, ClubMembership.Status.ACTIVE),
        ("treasurer", 4, ClubMembership.Status.ACTIVE),
        ("member", 5, ClubMembership.Status.ACTIVE),
        ("other", 5, ClubMembership.Status.ACTIVE),
        ("requester", None, ClubMembership.Status.REQUESTED),
    ):
        user = User.objects.create_user(
            username=f"{key}-{club.pk}", first_name=key.title(), last_name="Smith"
        )
        ClubMembership.objects.create(
            user=user, club=club, role=club.roles.get(rank=rank) if rank else None, status=state
        )
        people[key] = user
    people["outsider"] = User.objects.create_user(username=f"outsider-{club.pk}")
    return club, people


def post(club, author, title="Hello", body="", pinned=False, age_days=0):
    row = ann.post_announcement(actor=author, club=club, title=title, body=body, pinned=pinned)
    if age_days:
        ClubAnnouncement.objects.filter(pk=row.pk).update(
            created_at=timezone.now() - timedelta(days=age_days)
        )
        row.refresh_from_db()
    return row


def manage(club):
    return reverse("club_announcements_manage", args=[club.pk])


def act(club, row, action):
    return reverse("club_announcement_action", args=[club.pk, row.pk, action])


# --- editing --------------------------------------------------------------------------------------


def test_editing_marks_a_post_edited_and_tells_nobody():
    club, people = make_club()
    row = post(club, people["president"], "Old title", "Old text")
    notified = Notification.objects.count()
    assert row.edited_at is None
    ann.edit_announcement(actor=people["officer"], announcement=row, title="New title", body="x")
    row.refresh_from_db()
    assert (row.title, row.body) == ("New title", "x")
    assert row.edited_at is not None
    assert row.author_id == people["president"].pk  # the author does not change
    assert Notification.objects.count() == notified


def test_saving_without_a_change_does_not_say_edited():
    club, people = make_club()
    row = post(club, people["president"], "Same", "Text")
    ann.edit_announcement(actor=people["president"], announcement=row, title=" Same ", body="Text")
    row.refresh_from_db()
    assert row.edited_at is None


def test_an_edit_needs_the_role_flag_and_a_title():
    club, people = make_club()
    row = post(club, people["president"], "Keep", "Text")
    for who in ("member", "treasurer", "outsider"):
        with pytest.raises(ValidationError, match=ann.CANNOT_POST_ANNOUNCEMENTS):
            ann.edit_announcement(actor=people[who], announcement=row, title="Hacked", body="")
    with pytest.raises(ValidationError, match=ann.TITLE_REQUIRED):
        ann.edit_announcement(actor=people["officer"], announcement=row, title="  ", body="x")
    row.refresh_from_db()
    assert row.title == "Keep"


# --- deleting -------------------------------------------------------------------------------------


def test_deleting_removes_the_post_but_keeps_its_reports_and_the_bell_rows():
    club, people = make_club()
    row = post(club, people["president"], "Gone soon")
    ann.report_announcement(user=people["member"], announcement=row, reason="spam")
    bell = Notification.objects.filter(user=people["member"]).count()
    pk = row.pk
    ann.delete_announcement(actor=people["officer"], announcement=row)
    assert not ClubAnnouncement.objects.filter(pk=pk).exists()
    assert Report.objects.filter(target_type="announcement", target_id=pk).count() == 1
    assert Notification.objects.filter(user=people["member"]).count() == bell


def test_deleting_needs_the_role_flag():
    club, people = make_club()
    row = post(club, people["president"])
    with pytest.raises(ValidationError, match=ann.CANNOT_POST_ANNOUNCEMENTS):
        ann.delete_announcement(actor=people["member"], announcement=row)
    assert ClubAnnouncement.objects.filter(pk=row.pk).exists()


# --- pinning --------------------------------------------------------------------------------------


def test_pin_and_unpin():
    club, people = make_club()
    row = post(club, people["president"])
    ann.set_pinned(actor=people["officer"], announcement=row, pinned=True)
    row.refresh_from_db()
    assert row.pinned
    ann.set_pinned(actor=people["officer"], announcement=row, pinned=False)
    row.refresh_from_db()
    assert not row.pinned


def test_at_most_three_are_pinned_and_a_fourth_must_replace_one():
    club, people = make_club()
    pinned = [post(club, people["president"], f"Pinned {i}", pinned=True) for i in range(3)]
    fourth = post(club, people["president"], "Fourth")
    with pytest.raises(ValidationError, match=ann.PIN_LIMIT):
        ann.set_pinned(actor=people["president"], announcement=fourth, pinned=True)
    assert ClubAnnouncement.objects.filter(club=club, pinned=True).count() == 3

    ann.set_pinned(actor=people["president"], announcement=fourth, pinned=True, replace=pinned[0])
    now_pinned = set(
        ClubAnnouncement.objects.filter(club=club, pinned=True).values_list("title", flat=True)
    )
    assert now_pinned == {"Pinned 1", "Pinned 2", "Fourth"}


def test_the_replacement_must_be_a_pinned_post_of_this_club():
    club, people = make_club()
    for i in range(3):
        post(club, people["president"], f"Pinned {i}", pinned=True)
    fourth = post(club, people["president"], "Fourth")
    unpinned = post(club, people["president"], "Not pinned")
    other_club, other_people = make_club()
    foreign = post(other_club, other_people["president"], "Foreign", pinned=True)
    for bad in (unpinned, foreign):
        with pytest.raises(ValidationError, match=ann.NOT_PINNED_HERE):
            ann.set_pinned(actor=people["president"], announcement=fourth, pinned=True, replace=bad)
    assert ClubAnnouncement.objects.filter(club=club, pinned=True).count() == 3


def test_posting_straight_into_a_full_pin_list_is_refused_with_advice():
    club, people = make_club()
    for i in range(3):
        post(club, people["president"], f"Pinned {i}", pinned=True)
    with pytest.raises(ValidationError, match="unpinned"):
        post(club, people["president"], "Too many", pinned=True)
    assert not ClubAnnouncement.objects.filter(title="Too many").exists()


def test_pinning_an_already_pinned_post_when_full_is_fine():
    club, people = make_club()
    rows = [post(club, people["president"], f"P{i}", pinned=True) for i in range(3)]
    ann.set_pinned(actor=people["president"], announcement=rows[0], pinned=True)
    assert ClubAnnouncement.objects.filter(club=club, pinned=True).count() == 3


def test_pins_are_counted_per_club():
    club, people = make_club()
    other, other_people = make_club()
    for i in range(3):
        post(club, people["president"], f"P{i}", pinned=True)
    row = post(other, other_people["president"], "Elsewhere", pinned=True)
    assert row.pinned


# --- reading: members only ------------------------------------------------------------------------


def test_only_members_read_announcements():
    club, people = make_club()
    post(club, people["president"], "Inside")
    for who in ("president", "officer", "treasurer", "member"):
        assert ann.can_read_announcements(people[who], club)
        assert [a.title for a in ann.visible_announcements_for(club, people[who])] == ["Inside"]
    for who in ("requester", "outsider"):
        assert not ann.can_read_announcements(people[who], club)
        assert list(ann.visible_announcements_for(club, people[who])) == []
    assert list(ann.visible_announcements_for(club, None)) == []


# --- search, filter, pages ------------------------------------------------------------------------


def test_search_matches_title_and_text_ignoring_case():
    club, people = make_club()
    post(club, people["president"], "Soldering workshop", "Bring safety glasses")
    post(club, people["president"], "Photos", "From the DEMO day")
    post(club, people["president"], "Unrelated", "Nothing here")
    titles = lambda q: [a.title for a in ann.announcement_page(club, query=q).rows]  # noqa: E731
    assert titles("solder") == ["Soldering workshop"]
    assert titles("demo") == ["Photos"]
    assert titles("GLASSES") == ["Soldering workshop"]
    assert titles("nothing at all") == []
    assert len(titles("")) == 3


def test_search_is_not_a_wildcard_or_an_injection():
    club, people = make_club()
    post(club, people["president"], "Plain", "text")
    assert ann.announcement_page(club, query="%").rows == []
    assert ann.announcement_page(club, query="'; DROP TABLE x; --").rows == []
    assert ClubAnnouncement.objects.count() == 1


def test_filters_all_pinned_reported_and_counts_ignore_the_search():
    club, people = make_club()
    pin = post(club, people["president"], "Pinned one", pinned=True)
    flagged = post(club, people["president"], "Flagged one")
    post(club, people["president"], "Plain one")
    ann.report_announcement(user=people["member"], announcement=flagged, reason="spam")

    everything = ann.announcement_page(club)
    assert everything.counts == {"all": 3, "pinned": 1, "reported": 1}
    assert [a.pk for a in everything.pinned] == [pin.pk]
    assert {a.title for a in everything.rows} == {"Flagged one", "Plain one"}

    only_pinned = ann.announcement_page(club, filter="pinned")
    assert [a.pk for a in only_pinned.pinned] == [pin.pk] and only_pinned.rows == []
    only_reported = ann.announcement_page(club, filter="reported")
    assert [a.pk for a in only_reported.rows] == [flagged.pk]
    assert only_reported.report_counts == {flagged.pk: 1}

    searched = ann.announcement_page(club, query="plain", filter="all")
    assert searched.counts["all"] == 3  # the tab counts are the whole club
    assert [a.title for a in searched.rows] == ["Plain one"]
    assert ann.announcement_page(club, filter="bogus").filter == "all"


def test_a_closed_report_no_longer_counts_as_reported():
    club, people = make_club()
    row = post(club, people["president"])
    report = ann.report_announcement(user=people["member"], announcement=row, reason="wrong")
    assert ann.announcement_page(club).counts["reported"] == 1
    for closed in (Report.Status.RESOLVED, Report.Status.DISMISSED):
        Report.objects.filter(pk=report.pk).update(status=closed)
        assert ann.announcement_page(club).counts["reported"] == 0
    Report.objects.filter(pk=report.pk).update(status=Report.Status.IN_PROGRESS)
    assert ann.announcement_page(club).counts["reported"] == 1


def test_pages_of_ten_with_the_pinned_ones_kept_above():
    club, people = make_club()
    post(club, people["president"], "Pinned", pinned=True)
    for i in range(12):
        post(club, people["president"], f"Post {i:02d}", age_days=i)
    first = ann.announcement_page(club, page=1)
    second = ann.announcement_page(club, page=2)
    assert [a.title for a in first.pinned] == ["Pinned"]
    assert len(first.rows) == 10 and len(second.rows) == 2
    assert first.rows[0].title == "Post 00"  # newest first
    assert first.page.paginator.num_pages == 2
    assert ann.announcement_page(club, page=99).page.number == 2  # out of range: the last page
    assert ann.announcement_page(club, page="x").page.number == 1


# --- reporting ------------------------------------------------------------------------------------


def test_a_member_reports_a_post_once_and_the_admin_queue_gets_it():
    club, people = make_club()
    row = post(club, people["president"], "Dodgy link")
    report = ann.report_announcement(
        user=people["member"], announcement=row, reason="spam", note="  asks for\n a password "
    )
    assert report.target_type == "announcement" and report.target_id == row.pk
    assert report.user_id == people["member"].pk
    assert report.status == Report.Status.OPEN
    assert report.description == "Spam or a scam. asks for a password"
    assert ann.reported_by(people["member"], [row.pk]) == {row.pk}
    assert ann.reported_by(people["other"], [row.pk]) == set()
    with pytest.raises(ValidationError, match=ann.ALREADY_REPORTED):
        ann.report_announcement(user=people["member"], announcement=row, reason="spam")
    assert Report.objects.count() == 1


def test_you_cannot_report_your_own_post_or_without_a_reason_or_as_a_non_member():
    club, people = make_club()
    row = post(club, people["president"])
    with pytest.raises(ValidationError, match=ann.CANNOT_REPORT_OWN):
        ann.report_announcement(user=people["president"], announcement=row, reason="spam")
    with pytest.raises(ValidationError, match=ann.REPORT_REASON_REQUIRED):
        ann.report_announcement(user=people["member"], announcement=row, reason="")
    with pytest.raises(ValidationError, match=ann.REPORT_REASON_REQUIRED):
        ann.report_announcement(user=people["member"], announcement=row, reason="made-up")
    for who in ("outsider", "requester"):
        with pytest.raises(ValidationError, match=ann.ONLY_MEMBERS_REPORT):
            ann.report_announcement(user=people[who], announcement=row, reason="spam")
    assert Report.objects.count() == 0


def test_a_report_counts_toward_the_submission_cap_and_says_so():
    from resources.rate_limit import SUBMISSION_CAP

    club, people = make_club()
    rows = [post(club, people["president"], f"P{i}") for i in range(SUBMISSION_CAP)]
    ann.report_announcement  # noqa: B018  (the cap is shared with tips and registrations)
    for row in rows:
        ann.report_announcement(user=people["member"], announcement=row, reason="spam")
    extra = post(club, people["officer"], "One more")
    with pytest.raises(ValidationError):
        ann.report_announcement(user=people["member"], announcement=extra, reason="spam")


# --- the Manage announcements page ----------------------------------------------------------------


def test_the_manage_page_is_for_people_with_the_flag(client):
    club, people = make_club()
    post(club, people["president"], "Visible to officers")
    assert client.get(manage(club))["Location"].startswith("/accounts/login/")
    for who in ("member", "treasurer", "requester", "outsider"):
        client.force_login(people[who])
        assert client.get(manage(club)).status_code == 403, who
        assert client.post(manage(club), {"title": "x"}).status_code == 403, who
    for who in ("president", "officer"):
        client.force_login(people[who])
        response = client.get(manage(club))
        assert response.status_code == 200, who
        assert "Visible to officers" in response.content.decode()
    assert not ClubAnnouncement.objects.filter(title="x").exists()


def test_a_club_that_is_not_approved_has_no_manage_page(client):
    club, people = make_club(status=Club.Status.PENDING)
    client.force_login(people["president"])
    assert client.get(manage(club)).status_code == 404


def test_posting_from_the_page_and_a_bad_post_keeps_what_was_typed(client):
    club, people = make_club()
    client.force_login(people["officer"])
    assert client.post(manage(club), {"title": "Ready", "body": "Go"}).status_code == 302
    assert ClubAnnouncement.objects.get().title == "Ready"
    bad = client.post(manage(club), {"title": "", "body": "Typed text stays"})
    assert bad.status_code == 200
    html = bad.content.decode()
    assert "Typed text stays" in html and "This field is required" in html
    assert ClubAnnouncement.objects.count() == 1


def test_pinning_a_fourth_from_the_new_post_form_explains_what_to_do(client):
    club, people = make_club()
    for i in range(3):
        post(club, people["president"], f"P{i}", pinned=True)
    client.force_login(people["president"])
    response = client.post(manage(club), {"title": "Fourth", "body": "b", "pinned": "on"})
    assert response.status_code == 200
    assert "Post this one unpinned" in response.content.decode()
    assert "b</textarea>" in response.content.decode()


def test_the_page_shows_pinned_first_then_recent_with_by_lines_and_edited(client):
    club, people = make_club()
    pinned = post(club, people["president"], "Welcome back", pinned=True)
    ann.edit_announcement(
        actor=people["president"], announcement=pinned, title="Welcome back!", body=""
    )
    post(club, people["officer"], "Recent one")
    client.force_login(people["president"])
    html = client.get(manage(club)).content.decode()
    assert html.index("Welcome back!") < html.index("Recent one")
    assert "Pinned (1 of 3)" in html
    assert "President S." in html and "Officer S." in html
    assert "edited" in html


def test_search_and_filter_links_work_without_javascript(client):
    club, people = make_club()
    post(club, people["president"], "Soldering")
    post(club, people["president"], "Photos")
    client.force_login(people["president"])
    html = client.get(manage(club), {"q": "solder"}).content.decode()
    assert "Soldering" in html and "Photos" not in html
    assert 'value="solder"' in html
    none = client.get(manage(club), {"q": "zzz"}).content.decode()
    assert "No matches" in none
    empty_club, empty_people = make_club()
    client.force_login(empty_people["president"])
    assert "No announcements yet" in client.get(manage(empty_club)).content.decode()


def test_edit_state_shows_the_form_for_that_post_only(client):
    club, people = make_club()
    first = post(club, people["president"], "First post", "First body")
    second = post(club, people["president"], "Second post")
    client.force_login(people["president"])
    html = client.get(manage(club), {"edit": first.pk}).content.decode()
    assert 'value="First post"' in html and 'Shows "edited" after saving' in html
    assert 'value="Second post"' not in html
    assert f"edit={second.pk}" in html  # the other post still offers Edit


def test_saving_an_edit_returns_to_the_same_search_and_page(client):
    club, people = make_club()
    row = post(club, people["president"], "Soldering")
    client.force_login(people["president"])
    response = client.post(
        act(club, row, "edit"),
        {"e-title": "Soldering (moved)", "e-body": "Duke 220", "q": "solder", "f": "all"},
    )
    assert response.status_code == 302
    assert response["Location"] == manage(club) + "?q=solder"
    row.refresh_from_db()
    assert row.title == "Soldering (moved)" and row.edited_at


def test_an_invalid_edit_shows_the_errors_and_keeps_the_typed_text(client):
    club, people = make_club()
    row = post(club, people["president"], "Keep me", "Body")
    client.force_login(people["president"])
    response = client.post(act(club, row, "edit"), {"e-title": "", "e-body": "Typed again"})
    assert response.status_code == 200
    html = response.content.decode()
    assert "This field is required" in html and "Typed again" in html
    row.refresh_from_db()
    assert row.title == "Keep me"


def test_delete_asks_first_then_deletes(client):
    club, people = make_club()
    row = post(club, people["president"], "Old parts sale")
    client.force_login(people["president"])
    html = client.get(manage(club), {"delete": row.pk}).content.decode()
    assert "Delete this announcement?" in html
    assert "no longer open anything" in html
    assert ClubAnnouncement.objects.filter(pk=row.pk).exists()  # asking does nothing
    # the plain GET of the action route also only asks
    assert client.get(act(club, row, "delete"))["Location"].endswith(f"?delete={row.pk}")
    assert ClubAnnouncement.objects.filter(pk=row.pk).exists()
    assert client.post(act(club, row, "delete")).status_code == 302
    assert not ClubAnnouncement.objects.filter(pk=row.pk).exists()


def test_pinning_a_fourth_asks_which_to_unpin_and_swaps_them(client):
    club, people = make_club()
    pinned = [post(club, people["president"], f"Pinned {i}", pinned=True) for i in range(3)]
    fourth = post(club, people["president"], "Fourth")
    client.force_login(people["president"])

    asked = client.post(act(club, fourth, "pin"))
    assert asked.status_code == 302 and asked["Location"].endswith(f"pin={fourth.pk}")
    html = client.get(asked["Location"]).content.decode()
    assert "3 are already pinned" in html
    for row in pinned:
        assert f'value="{row.pk}"' in html

    done = client.post(act(club, fourth, "pin"), {"unpin": pinned[1].pk})
    assert done.status_code == 302 and "pin=" not in done["Location"]
    titles = set(
        ClubAnnouncement.objects.filter(club=club, pinned=True).values_list("title", flat=True)
    )
    assert titles == {"Pinned 0", "Pinned 2", "Fourth"}


def test_pin_with_room_and_unpin_post_straight_away(client):
    club, people = make_club()
    row = post(club, people["president"])
    client.force_login(people["officer"])
    assert client.post(act(club, row, "pin")).status_code == 302
    row.refresh_from_db()
    assert row.pinned
    assert client.post(act(club, row, "unpin")).status_code == 302
    row.refresh_from_db()
    assert not row.pinned


def test_the_action_routes_check_the_role_the_club_and_the_action(client):
    club, people = make_club()
    other, other_people = make_club()
    row = post(club, people["president"], "Mine")
    foreign = post(other, other_people["president"], "Not this club's")
    client.force_login(people["member"])
    for action in ("edit", "delete", "pin", "unpin"):
        assert client.post(act(club, row, action), {"e-title": "x"}).status_code == 403, action
    assert ClubAnnouncement.objects.filter(pk=row.pk, title="Mine", pinned=False).exists()

    client.force_login(people["president"])
    assert client.post(act(club, foreign, "delete")).status_code == 404  # another club's post
    assert client.post(act(club, row, "explode")).status_code == 404
    assert ClubAnnouncement.objects.filter(pk=foreign.pk).exists()

    client.logout()
    assert client.post(act(club, row, "delete"))["Location"].startswith("/accounts/login/")
    assert ClubAnnouncement.objects.filter(pk=row.pk).exists()


def test_reported_posts_are_flagged_on_the_manage_page_and_filterable(client):
    club, people = make_club()
    flagged = post(club, people["president"], "Flagged post")
    post(club, people["president"], "Fine post")
    ann.report_announcement(user=people["member"], announcement=flagged, reason="spam")
    ann.report_announcement(user=people["other"], announcement=flagged, reason="other")
    client.force_login(people["president"])
    html = client.get(manage(club)).content.decode()
    assert "2 reports, sent to an admin" in html
    only = client.get(manage(club), {"f": "reported"}).content.decode()
    assert "Flagged post" in only and "Fine post" not in only
    assert "does not say who" not in only  # the reporter is never shown
    assert people["member"].username not in html and "Member S." not in html


def test_long_lists_page_with_previous_and_next_keeping_the_search(client):
    club, people = make_club()
    for i in range(23):
        post(club, people["president"], f"Build night {i:02d}", age_days=i)
    client.force_login(people["president"])
    html = client.get(manage(club), {"q": "build", "page": 2}).content.decode()
    assert "Page 2 of 3" in html
    assert "q=build&amp;page=1" in html and "q=build&amp;page=3" in html


# --- the club page's Announcements tab ------------------------------------------------------------


def club_page(client, club, **params):
    return client.get(reverse("club_detail", args=[club.pk]), params).content.decode()


def test_members_see_announcements_with_a_search_and_a_report_flag(client):
    club, people = make_club()
    # A plain member cannot post, but an author who was later demoted still has their old posts.
    mine = ClubAnnouncement.objects.create(
        club=club, author=people["member"], title="Posted by the member"
    )
    theirs = post(club, people["president"], "Posted by the president", "Duke 220")
    client.force_login(people["member"])
    html = club_page(client, club)
    assert "Posted by the president" in html
    assert reverse("club_announcement_report", args=[club.pk, theirs.pk]) in html
    assert reverse("club_announcement_report", args=[club.pk, mine.pk]) not in html  # not your own
    found = club_page(client, club, aq="duke")
    assert "Posted by the president" in found and "Posted by the member" not in found
    assert 'value="duke"' in found
    assert "No matches" in club_page(client, club, aq="zzzz")


def test_the_flag_turns_solid_once_reported(client):
    club, people = make_club()
    row = post(club, people["president"], "Flag me")
    client.force_login(people["member"])
    ann.report_announcement(user=people["member"], announcement=row, reason="spam")
    html = club_page(client, club)
    assert reverse("club_announcement_report", args=[club.pk, row.pk]) not in html
    assert "You reported this announcement" in html


def test_visitors_and_other_students_are_asked_to_join(client):
    club, people = make_club()
    post(club, people["president"], "Private note")
    for viewer in (None, "outsider", "requester"):
        if viewer is None:
            client.logout()
        else:
            client.force_login(people[viewer])
        html = club_page(client, club)
        assert "Private note" not in html
        assert "Join the club to read announcements" in html


def test_the_tab_pages_ten_at_a_time(client):
    club, people = make_club()
    for i in range(12):
        post(club, people["president"], f"News {i:02d}", age_days=i)
    client.force_login(people["member"])
    first = club_page(client, club)
    assert "News 00" in first and "News 11" not in first and "Page 1 of 2" in first
    second = club_page(client, club, ap=2)
    assert "News 11" in second and "Page 2 of 2" in second


# --- reporting from the page ----------------------------------------------------------------------


def report_url(club, row):
    return reverse("club_announcement_report", args=[club.pk, row.pk])


def test_the_report_form_works_without_javascript(client):
    club, people = make_club()
    row = post(club, people["president"], "Report me")
    client.force_login(people["member"])
    page = client.get(report_url(club, row))
    assert page.status_code == 200
    html = page.content.decode()
    for label in ann.REPORT_REASONS.values():
        assert label in html
    sent = client.post(report_url(club, row), {"reason": "inappropriate", "note": "rude"})
    assert sent.status_code == 302 and sent["Location"].endswith("#announcements")
    assert Report.objects.get().description == "Inappropriate or harassing. rude"


def test_a_report_without_a_reason_shows_the_form_again(client):
    club, people = make_club()
    row = post(club, people["president"])
    client.force_login(people["member"])
    response = client.post(report_url(club, row), {"note": "hmm"})
    assert response.status_code == 200
    assert ann.REPORT_REASON_REQUIRED in response.content.decode()
    assert Report.objects.count() == 0


def test_your_own_post_and_a_second_report_bounce_back_to_the_club_page(client):
    club, people = make_club()
    row = post(club, people["president"])
    client.force_login(people["president"])
    own = client.post(report_url(club, row), {"reason": "spam"})
    assert own.status_code == 302 and Report.objects.count() == 0
    client.force_login(people["member"])
    assert client.post(report_url(club, row), {"reason": "spam"}).status_code == 302
    again = client.post(report_url(club, row), {"reason": "spam"})
    assert again.status_code == 302 and Report.objects.count() == 1


def test_only_members_reach_the_report_form(client):
    club, people = make_club()
    row = post(club, people["president"])
    assert client.get(report_url(club, row))["Location"].startswith("/accounts/login/")
    for who in ("outsider", "requester"):
        client.force_login(people[who])
        assert client.get(report_url(club, row)).status_code == 403
        assert client.post(report_url(club, row), {"reason": "spam"}).status_code == 403
    other, _ = make_club()
    client.force_login(people["member"])
    foreign_row = post(other, other.memberships.get(role__rank=1).user)
    assert client.get(report_url(club, foreign_row)).status_code == 404  # wrong club in the URL
    assert Report.objects.count() == 0

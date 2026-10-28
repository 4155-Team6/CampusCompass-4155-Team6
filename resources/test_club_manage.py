"""The Manage tab and club page additions: https-only website, the recruiting switch and note, the
scrolling member and event lists with server-side search, adding a member by name, username or ID,
and the notice when an officer leaves (docs/redesign/Club-Manage.dc.html, Club-Public-View.dc.html).
"""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from resources.accounts import profile_for
from resources.clubs import leave_club, update_club_info
from resources.forms import AddMemberForm, ClubInfoForm
from resources.models import (
    RECRUITING_NOTE_MAX,
    Club,
    ClubInvite,
    ClubMembership,
    Event,
    EventRegistration,
    Notification,
    club_website_problem,
)
from resources.templatetags.club_extras import safe_website
from resources.test_club_announcements import make_club

pytestmark = pytest.mark.django_db
User = get_user_model()

INFO = {
    "description": "We build robots.",
    "category": "academic",
    "contact_email": "robots@example.edu",
    "meeting_info": "Fridays 6 PM",
    "website": "",
    "recruiting_note": "",
}


def info_url(club):
    return reverse("club_edit_info", args=[club.pk])


def detail(club):
    return reverse("club_detail", args=[club.pk])


def page(client, club, **params):
    return client.get(detail(club), params).content.decode()


def manage_panel(html):
    start = html.index('id="manage"')
    return html[start:]


# --- the website ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "value",
    [
        "http://example.org",
        "javascript:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "ftp://example.org",
        "example.org",
        "https://",
        "https:///nohost",
        "https://exa mple.org",
        "//example.org",
        "https:example.org",
        "HTTP://EXAMPLE.ORG",
    ],
)
def test_only_https_addresses_are_accepted_as_a_website(value):
    assert club_website_problem(value)
    form = ClubInfoForm({**INFO, "website": value}, instance=Club(name="x"))
    assert not form.is_valid() and "website" in form.errors


@pytest.mark.parametrize(
    "value", ["", "https://charlotterobotics.example.org", "https://example.org/a/b?c=d#e"]
)
def test_an_https_address_or_nothing_is_fine(value):
    assert club_website_problem(value) is None
    assert ClubInfoForm({**INFO, "website": value}, instance=Club(name="x")).is_valid()


def test_the_model_refuses_a_bad_website_too_so_the_admin_cannot_save_one():
    club, _ = make_club()
    club.website = "javascript:alert(1)"
    with pytest.raises(ValidationError) as error:
        club.full_clean()
    assert "website" in error.value.message_dict


def test_a_link_is_only_written_for_an_https_address():
    assert safe_website("https://example.org") == "https://example.org"
    for bad in ("javascript:alert(1)", "http://example.org", "data:x", "", None):
        assert safe_website(bad) == ""


def test_a_stored_unsafe_website_never_becomes_a_link(client):
    club, people = make_club()
    Club.objects.filter(pk=club.pk).update(website="javascript:alert(1)")  # bypasses validation
    client.force_login(people["member"])
    html = page(client, club)
    assert "javascript:alert" not in html


def test_the_website_shows_as_a_safe_link_on_the_club_page(client):
    club, people = make_club()
    Club.objects.filter(pk=club.pk).update(website="https://charlotterobotics.example.org")
    html = page(client, club)
    assert 'href="https://charlotterobotics.example.org"' in html
    assert 'rel="noopener noreferrer"' in html


# --- the recruiting switch and note ---------------------------------------------------------------


def test_the_note_is_limited_to_120_characters():
    assert RECRUITING_NOTE_MAX == 120
    ok = ClubInfoForm({**INFO, "recruiting": "on", "recruiting_note": "x" * 120}, instance=Club())
    assert ok.is_valid()
    too_long = ClubInfoForm({**INFO, "recruiting_note": "x" * 121}, instance=Club())
    assert not too_long.is_valid() and "recruiting_note" in too_long.errors


def test_an_officer_saves_the_website_and_recruiting_from_the_manage_tab(client):
    club, people = make_club()
    client.force_login(people["officer"])
    response = client.post(
        info_url(club),
        {
            **INFO,
            "website": "https://charlotterobotics.example.org",
            "recruiting": "on",
            "recruiting_note": "  Officer applications   due Oct 31  ",
        },
    )
    assert response.status_code == 302
    club.refresh_from_db()
    assert club.website == "https://charlotterobotics.example.org"
    assert club.recruiting is True
    assert club.recruiting_note == "Officer applications due Oct 31"


def test_a_bad_website_re_renders_the_manage_tab_with_the_error_and_saves_nothing(client):
    club, people = make_club()
    client.force_login(people["officer"])
    response = client.post(info_url(club), {**INFO, "website": "http://example.org"})
    assert response.status_code == 200
    assert "Start the website with https://" in response.content.decode()
    club.refresh_from_db()
    assert club.website == ""


def test_switching_recruiting_off_unsets_it(client):
    club, people = make_club()
    Club.objects.filter(pk=club.pk).update(recruiting=True, recruiting_note="Join us")
    client.force_login(people["officer"])
    client.post(info_url(club), {**INFO})  # an unchecked box sends nothing
    club.refresh_from_db()
    assert club.recruiting is False


def test_update_club_info_leaves_the_new_fields_alone_when_not_given():
    club, people = make_club()
    Club.objects.filter(pk=club.pk).update(
        website="https://example.org", recruiting=True, recruiting_note="Hi"
    )
    club.refresh_from_db()
    update_club_info(
        actor=people["officer"],
        club=club,
        description="d",
        category="arts",
        contact_email="",
        meeting_info="",
    )
    club.refresh_from_db()
    assert (club.website, club.recruiting, club.recruiting_note) == (
        "https://example.org",
        True,
        "Hi",
    )


def test_a_member_cannot_change_the_recruiting_setting(client):
    club, people = make_club()
    client.force_login(people["member"])
    assert client.post(info_url(club), {**INFO, "recruiting": "on"}).status_code == 403
    club.refresh_from_db()
    assert club.recruiting is False


def test_the_club_page_shows_the_pill_and_banner_to_everyone_when_recruiting(client):
    club, people = make_club()
    assert "Accepting members" not in page(client, club)
    Club.objects.filter(pk=club.pk).update(
        recruiting=True, recruiting_note="Apply at a build night"
    )
    for viewer in (None, "outsider", "member"):
        if viewer is None:
            client.logout()
        else:
            client.force_login(people[viewer])
        html = page(client, club)
        assert "Accepting members" in html and "Accepting new members." in html
        assert "Apply at a build night" in html


def test_the_note_is_escaped(client):
    club, people = make_club()
    Club.objects.filter(pk=club.pk).update(recruiting=True, recruiting_note="<script>x</script>")
    html = page(client, club)
    assert "<script>x</script>" not in html and "&lt;script&gt;" in html


def test_the_clubs_card_shows_the_pill_and_note_only_for_a_recruiting_club(client):
    club, people = make_club()
    make_club()  # a second club that is not recruiting
    assert "Accepting members" not in client.get(reverse("club_list")).content.decode()
    Club.objects.filter(pk=club.pk).update(recruiting=True, recruiting_note="Apply Friday")
    html = client.get(reverse("club_list")).content.decode()
    assert html.count("Accepting members") == 1
    assert "Apply Friday" in html


# --- the member list ------------------------------------------------------------------------------


def named(club, first, last, rank=5):
    user = User.objects.create_user(
        username=f"{first.lower()}{last.lower()}", first_name=first, last_name=last
    )
    ClubMembership.objects.create(
        user=user, club=club, role=club.roles.get(rank=rank), status=ClubMembership.Status.ACTIVE
    )
    return user


def test_the_member_list_scrolls_and_searches_by_name_or_username(client):
    club, people = make_club()
    named(club, "Alex", "Li")
    named(club, "Kai", "Patel")
    client.force_login(people["president"])
    html = manage_panel(page(client, club))
    assert 'class="cc-manage-list cc-manage-scroll"' in html
    assert 'aria-label="Members, scrolls inside the card"' in html
    found = manage_panel(page(client, club, mq="patel"))
    assert "Kai Patel" in found and "Alex Li" not in found
    by_username = manage_panel(page(client, club, mq="alexli"))
    assert "Alex Li" in by_username and "Kai Patel" not in by_username
    assert "No members match" in manage_panel(page(client, club, mq="zzzz"))


def test_the_member_filters_split_officers_from_members(client):
    club, people = make_club()
    named(club, "Plain", "Member")
    client.force_login(people["president"])
    everyone = manage_panel(page(client, club))
    assert 'All <span class="cc-ann-count">6</span>' in everyone
    assert 'Officers <span class="cc-ann-count">3</span>' in everyone
    assert 'Members <span class="cc-ann-count">3</span>' in everyone
    officers = manage_panel(page(client, club, mf="officers"))
    assert "Plain Member" not in officers and "President Smith" in officers
    members = manage_panel(page(client, club, mf="members"))
    assert "Plain Member" in members and "President Smith" not in members
    assert "Plain Member" in manage_panel(page(client, club, mf="bogus"))  # unknown: all


def test_a_member_search_reopens_the_manage_tab(client):
    club, people = make_club()
    client.force_login(people["president"])
    assert 'data-initial-tab="manage"' in page(client, club, mq="x")
    assert 'data-initial-tab="manage"' not in page(client, club)


def test_the_member_list_is_only_for_people_who_can_manage_members(client):
    club, people = make_club()
    client.force_login(people["officer"])  # can post events, not manage members
    html = manage_panel(page(client, club, mq="president"))
    assert 'id="manage-members"' not in html
    assert people["president"].username not in html


def test_member_search_text_is_escaped(client):
    club, people = make_club()
    client.force_login(people["president"])
    html = page(client, club, mq='"><script>alert(1)</script>')
    assert "<script>alert(1)</script>" not in html


# --- adding a member ------------------------------------------------------------------------------


def test_add_a_member_by_username_ignoring_case():
    user = User.objects.create_user("SmritiR")
    form = AddMemberForm({"username": " smritir "})
    assert form.is_valid() and form.cleaned_data["username"] == user
    assert not AddMemberForm({"username": "nobody"}).is_valid()


def test_add_a_member_by_campus_compass_id():
    user = User.objects.create_user("idperson")
    campus_id = profile_for(user).campus_id
    form = AddMemberForm({"username": str(campus_id)})
    assert form.is_valid() and form.cleaned_data["username"] == user
    assert not AddMemberForm({"username": "999999999"}).is_valid()


def test_add_a_member_by_full_name_only_when_one_student_has_it():
    unique = User.objects.create_user("jl", first_name="Jordan", last_name="Lee")
    User.objects.create_user("pw1", first_name="Priya", last_name="Walsh")
    User.objects.create_user("pw2", first_name="Priya", last_name="Walsh")
    ok = AddMemberForm({"username": "jordan  LEE"})
    assert ok.is_valid() and ok.cleaned_data["username"] == unique
    twice = AddMemberForm({"username": "Priya Walsh"})
    assert not twice.is_valid()
    assert "More than one student" in twice.errors["username"][0]


def test_the_invite_control_invites_by_name_from_the_manage_tab(client):
    club, people = make_club()
    newcomer = User.objects.create_user("jl", first_name="Jordan", last_name="Lee")
    client.force_login(people["president"])
    response = client.post(
        reverse("club_invite_member", args=[club.pk]), {"username": "Jordan Lee"}
    )
    assert response.status_code == 302
    assert ClubInvite.objects.get(club=club, invited_user=newcomer).status == "pending"
    html = manage_panel(page(client, club))
    assert "Invite a student: name, username or Campus Compass ID" in html


# --- the events list ------------------------------------------------------------------------------


def make_event(club, title, start_in, **fields):
    start = timezone.now() + start_in
    return Event.objects.create(
        club=club,
        title=title,
        start_time=start,
        end_time=start + timedelta(hours=2),
        **fields,
    )


def test_events_you_can_manage_has_three_tabs_with_counts(client):
    club, people = make_club()
    make_event(club, "Build night", timedelta(days=2), capacity=30)
    make_event(club, "Competition prep", timedelta(days=9))
    make_event(club, "Last month", -timedelta(days=30))
    make_event(club, "Called off", timedelta(days=4), status=Event.Status.CANCELLED)
    make_event(club, "Archived one", timedelta(days=4), status=Event.Status.ARCHIVED)
    client.force_login(people["officer"])
    upcoming = manage_panel(page(client, club))
    assert 'Upcoming <span class="cc-ann-count">2</span>' in upcoming
    assert 'Past <span class="cc-ann-count">1</span>' in upcoming
    assert 'Cancelled <span class="cc-ann-count">1</span>' in upcoming
    assert "Build night" in upcoming and "Competition prep" in upcoming
    assert "Last month" not in upcoming and "Called off" not in upcoming
    assert "Archived one" not in upcoming
    past = manage_panel(page(client, club, et="past"))
    assert "Last month" in past and "Build night" not in past
    last_month = Event.objects.get(title="Last month")
    assert reverse("event_edit", args=[last_month.pk]) not in past  # nothing to edit once over
    assert reverse("event_cancel", args=[last_month.pk]) not in past
    cancelled = manage_panel(page(client, club, et="cancelled"))
    assert "Called off" in cancelled and ">Reactivate<" in cancelled
    assert "Build night" not in cancelled


def test_events_are_searched_by_title_and_the_tab_is_kept(client):
    club, people = make_club()
    make_event(club, "Soldering workshop", timedelta(days=2))
    make_event(club, "Build night", timedelta(days=3))
    client.force_login(people["officer"])
    found = manage_panel(page(client, club, eq="solder", et="upcoming"))
    assert "Soldering workshop" in found and "Build night" not in found
    assert 'value="solder"' in found
    assert "No matches" in manage_panel(page(client, club, eq="zzz"))
    assert 'data-initial-tab="manage"' in page(client, club, eq="solder")


def test_an_event_row_shows_time_place_taken_and_a_status_pill(client):
    club, people = make_club()
    open_event = make_event(
        club, "Open one", timedelta(days=2), capacity=30, location_detail="Duke 220"
    )
    full = make_event(club, "Full one", timedelta(days=3), capacity=1, waitlist_cap=5)
    members = make_event(club, "Members one", timedelta(days=4), members_only=True)
    EventRegistration.objects.create(user=people["member"], event=open_event, status="registered")
    EventRegistration.objects.create(user=people["member"], event=full, status="registered")
    EventRegistration.objects.create(user=people["other"], event=full, status="waitlisted")
    EventRegistration.objects.create(user=people["president"], event=full, status="waitlisted")
    client.force_login(people["officer"])
    html = manage_panel(page(client, club))
    assert "Duke 220 · 1 of 30" in html
    assert "Full, 2 waiting" in html
    assert ">Members only</span>" in html and ">Open</span>" in html
    assert members.title in html


def test_the_events_list_is_not_shown_without_the_post_events_flag(client):
    club, people = make_club()
    make_event(club, "Secret planning", timedelta(days=2))
    client.force_login(people["member"])  # a plain member has no Manage flags at all
    html = page(client, club, eq="secret")
    assert 'id="manage"' not in html and 'id="manage-events"' not in html


# --- an officer leaving ---------------------------------------------------------------------------


def leaders_notified(club):
    return {
        n.user.username
        for n in Notification.objects.filter(message__contains="left")
        if "Nobody has to replace" in n.message
    }


def test_when_an_officer_leaves_the_president_and_vice_president_are_told():
    club, people = make_club()
    vice = User.objects.create_user("vicey", first_name="Vi", last_name="Ce")
    ClubMembership.objects.create(
        user=vice, club=club, role=club.roles.get(rank=2), status=ClubMembership.Status.ACTIVE
    )
    leave_club(user=people["officer"], club=club)
    note = Notification.objects.get(user=people["president"], message__contains="left")
    assert "Officer Smith left" in note.message and "(Officer)" in note.message
    assert note.link_url == detail(club) + "#manage-members"
    assert Notification.objects.filter(user=vice, message__contains="left").count() == 1
    assert leaders_notified(club) == {people["president"].username, "vicey"}
    # the officer who left, the treasurer and plain members hear nothing
    assert not Notification.objects.filter(user=people["officer"]).exists()
    assert not Notification.objects.filter(user=people["member"]).exists()


def test_a_treasurer_and_a_vice_president_leaving_are_officers_too():
    club, people = make_club()
    leave_club(user=people["treasurer"], club=club)
    assert leaders_notified(club) == {people["president"].username}
    vice = User.objects.create_user("vicey2")
    ClubMembership.objects.create(
        user=vice, club=club, role=club.roles.get(rank=2), status=ClubMembership.Status.ACTIVE
    )
    Notification.objects.all().delete()
    leave_club(user=vice, club=club)
    assert leaders_notified(club) == {people["president"].username}  # not told about themselves


def test_a_plain_member_a_withdrawn_request_and_a_president_tell_nobody_this():
    club, people = make_club()
    leave_club(user=people["member"], club=club)
    leave_club(user=people["requester"], club=club)
    assert leaders_notified(club) == set()
    leave_club(user=people["president"], club=club)  # succession has its own notice
    assert leaders_notified(club) == set()


def test_the_manage_tab_explains_the_notice(client):
    club, people = make_club()
    client.force_login(people["president"])
    html = manage_panel(page(client, club))
    assert "Officer left" in html
    assert "the president and vice president get a plain notice" in html


def test_every_manage_section_the_script_toggles_has_a_summary(client):
    """club_page.js reads ``summary`` of every ``.cc-manage-section``; a section without one
    throws and stops the rest of the page's script (found with a browser, not a unit test)."""
    club, people = make_club()
    client.force_login(people["president"])
    html = manage_panel(page(client, club))
    import re

    for match in re.finditer(
        r'<(\w+)[^>]*class="[^"]*\bcc-manage-section\b[^"]*"[^>]*>(.*?)</\1>', html, re.S
    ):
        tag, body = match.groups()
        assert tag == "details" and "<summary" in body

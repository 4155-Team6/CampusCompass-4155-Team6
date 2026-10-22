"""Phase 10 tasks 7-8 (Group B): the tip form, type badges, Confirm/Resolved
votes and type filter on the detail pages (task 7), and tip counts and
most-severe-type badges on map pins and panels (task 8).

In its own file (not appended to tests.py) for the same reason
test_phase7_events_ui.py is: it merges without an end-of-file conflict.
Group A's rules themselves (resolution threshold, expiry maths, one vote
per user) are covered in test_tip_votes.py and test_phase5_backend.py; this
file covers the pages and the map payload built on top of them.
"""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from resources.models import Building, Resource, Tip, TipVote
from resources.tip_display import TIP_SEVERITY, most_severe, tip_summaries
from resources.views import map_payload

TEST_PASSWORD = "compass-test-pw-tips"

_PLAIN_STATIC_STORAGE = override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
)


def _student(username="student"):
    return get_user_model().objects.create_user(username=username, password=TEST_PASSWORD)


def _building(name="Atkins Library", campus_number="0004"):
    return Building.objects.create(
        name=name,
        campus_number=campus_number,
        latitude=Decimal("35.305808"),
        longitude=Decimal("-80.732184"),
    )


def _resource(name="Study room", building=None):
    return Resource.objects.create(
        name=name,
        building=building,
        latitude=Decimal("35.306000"),
        longitude=Decimal("-80.733000"),
    )


def _tip(user, *, tip_type="issue", **fields):
    if tip_type == "availability":
        fields.setdefault("availability_signal", "moderate")
    return Tip.objects.create(user=user, tip_type=tip_type, **fields)


def _main(response):
    content = response.content.decode()
    return content[content.index("<main>") : content.index("</main>")]


# --- Task 7: the form ---------------------------------------------------------


@pytest.mark.django_db
def test_a_non_availability_tip_needs_no_signal(client):
    resource = _resource()
    student = _student()
    client.force_login(student)
    response = client.post(
        reverse("submit_tip", args=[resource.pk]),
        {
            "tip_type": "issue",
            "text": "Projector is broken.",
            "expiry": "default",
        },
    )
    assert response.status_code == 302
    tip = Tip.objects.get(resource=resource)
    assert tip.tip_type == "issue"
    assert tip.availability_signal is None
    # The issue default lifetime is 4 days.
    assert timedelta(days=3, hours=23) < tip.expires_at - timezone.now() <= timedelta(days=4)


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_an_availability_tip_without_a_signal_is_rejected_with_a_field_error(client):
    resource = _resource()
    client.force_login(_student())
    response = client.post(
        reverse("submit_tip", args=[resource.pk]),
        {"tip_type": "availability", "text": "", "expiry": "default"},
    )
    assert response.status_code == 200
    assert "An availability tip needs an availability signal." in response.content.decode()
    assert not Tip.objects.exists()


@pytest.mark.django_db
def test_a_signal_sent_with_a_non_availability_type_is_not_stored(client):
    resource = _resource()
    client.force_login(_student())
    client.post(
        reverse("submit_tip", args=[resource.pk]),
        {"tip_type": "heads_up", "availability_signal": "full", "expiry": "default"},
    )
    assert Tip.objects.get().availability_signal is None


@pytest.mark.django_db
def test_the_author_can_choose_never_for_expiry(client):
    resource = _resource()
    client.force_login(_student())
    client.post(
        reverse("submit_tip", args=[resource.pk]),
        {"tip_type": "heads_up", "expiry": "never"},
    )
    assert Tip.objects.get().expires_at is None


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_the_form_offers_every_type_and_every_expiry_choice(client):
    client.force_login(_student())
    main = _main(client.get(reverse("resource_detail", args=[_resource().pk])))
    for value, _label in Tip.TipType.choices:
        assert f'name="tip_type" value="{value}"' in main
    for preset in ("default", "24h", "1w", "never"):
        assert f'value="{preset}"' in main


@pytest.mark.django_db
def test_a_building_tip_can_be_about_the_building_alone(client):
    building = _building()
    client.force_login(_student())
    response = client.post(
        reverse("submit_building_tip", args=[building.pk]),
        {"tip_type": "accessibility", "text": "Ramp entrance closed.", "expiry": "default"},
    )
    assert response.status_code == 302
    assert response.url == reverse("building_detail", args=[building.pk])
    tip = Tip.objects.get()
    assert tip.building == building
    assert tip.resource is None


@pytest.mark.django_db
def test_a_building_tip_can_also_name_a_resource_inside_it(client):
    building = _building()
    room = _resource(building=building)
    client.force_login(_student())
    client.post(
        reverse("submit_building_tip", args=[building.pk]),
        {"tip_type": "issue", "resource": room.pk, "expiry": "default"},
    )
    tip = Tip.objects.get()
    assert (tip.building, tip.resource) == (building, room)


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_a_building_tip_cannot_name_a_resource_from_another_building(client):
    building = _building()
    elsewhere = _resource(building=_building(name="Union", campus_number="0099"))
    client.force_login(_student())
    response = client.post(
        reverse("submit_building_tip", args=[building.pk]),
        {"tip_type": "issue", "resource": elsewhere.pk, "expiry": "default"},
    )
    assert response.status_code == 200
    assert not Tip.objects.exists()


@pytest.mark.django_db
def test_submitting_a_building_tip_requires_sign_in(client):
    building = _building()
    response = client.post(
        reverse("submit_building_tip", args=[building.pk]),
        {"tip_type": "issue", "expiry": "default"},
    )
    assert response.status_code == 302
    assert reverse("login") in response.url
    assert not Tip.objects.exists()


# --- Task 7: the list, badges and filter -------------------------------------


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_only_active_unexpired_tips_are_listed_each_with_a_type_badge(client):
    resource = _resource()
    author = _student("author")
    _tip(author, resource=resource, text="Live issue")
    _tip(
        author, resource=resource, text="Old news", expires_at=timezone.now() - timedelta(minutes=1)
    )
    _tip(author, resource=resource, text="Already fixed", status=Tip.Status.RESOLVED)
    _tip(author, tip_type="recommendation", resource=resource, text="Try the window seats")

    main = _main(client.get(reverse("resource_detail", args=[resource.pk])))
    assert "Active tips" in main
    assert "Live issue" in main
    assert "Try the window seats" in main
    assert "Old news" not in main
    assert "Already fixed" not in main
    assert 'class="cc-tip-badge cc-tip-badge--issue">Issue<' in main
    assert 'class="cc-tip-badge cc-tip-badge--recommendation">Recommendation<' in main
    assert author.username not in main  # tips stay anonymous


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_the_type_filter_shows_only_that_type(client):
    resource = _resource()
    author = _student("author")
    _tip(author, resource=resource, text="Broken outlet")
    _tip(author, tip_type="heads_up", resource=resource, text="Fire drill at 3")

    url = reverse("resource_detail", args=[resource.pk])
    main = _main(client.get(url, {"type": "heads_up"}))
    assert "Fire drill at 3" in main
    assert "Broken outlet" not in main
    assert 'href="?type=heads_up#tips" aria-current="true"' in main

    # An unknown type falls back to showing everything.
    main = _main(client.get(url, {"type": "nonsense"}))
    assert "Fire drill at 3" in main and "Broken outlet" in main


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_the_building_page_lists_the_tips_attached_to_it(client):
    building = _building()
    room = _resource("Room 110", building=building)
    author = _student("author")
    _tip(author, building=building, resource=room, text="Door sticks")
    _tip(author, resource=room, text="Resource-only tip")

    main = _main(client.get(reverse("building_detail", args=[building.pk])))
    assert "Door sticks" in main
    assert "Resource-only tip" not in main


# --- Task 7: Confirm / Resolved ----------------------------------------------


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_vote_buttons_show_counts(client):
    resource = _resource()
    tip = _tip(_student("author"), resource=resource)
    viewer = _student("viewer")
    TipVote.objects.create(user=_student("other"), tip=tip, kind="confirm")
    TipVote.objects.create(user=viewer, tip=tip, kind="confirm")
    TipVote.objects.create(user=_student("third"), tip=tip, kind="resolved")

    client.force_login(viewer)
    main = _main(client.get(reverse("resource_detail", args=[resource.pk])))
    # Phase 20e: arrows with the confirmed count between them, the resolved count beside the down
    # arrow (above zero), and your own vote filled.
    assert 'aria-label="Still true (2 confirmed)"' in main
    assert 'aria-label="No longer true (1 marked resolved)"' in main
    assert 'data-confirm-count aria-hidden="true">2<' in main
    assert 'data-resolved-count aria-hidden="true">1<' in main


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_anonymous_visitors_see_counts_but_no_vote_buttons(client):
    resource = _resource()
    _tip(_student("author"), resource=resource)
    main = _main(client.get(reverse("resource_detail", args=[resource.pk])))
    assert "cc-votes--readonly" in main and "cc-vote-btn" not in main  # counts, no buttons
    assert "Sign in to vote" in main
    assert reverse("tip_vote", args=[Tip.objects.get().pk]) not in main


@pytest.mark.django_db
def test_a_confirm_vote_on_an_availability_tip_extends_it_by_thirty_minutes(client):
    resource = _resource()
    tip = _tip(
        _student("author"),
        tip_type="availability",
        resource=resource,
        expires_at=timezone.now() + timedelta(hours=1),
    )
    before = tip.expires_at
    client.force_login(_student("voter"))
    next_url = reverse("resource_detail", args=[resource.pk])
    response = client.post(
        reverse("tip_vote", args=[tip.pk]), {"kind": "confirm", "next": next_url}
    )
    assert response.status_code == 302
    assert response.url == next_url
    tip.refresh_from_db()
    assert tip.expires_at - before == timedelta(minutes=30)


@pytest.mark.django_db
def test_a_second_vote_replaces_the_first(client):
    tip = _tip(_student("author"), resource=_resource())
    voter = _student("voter")
    client.force_login(voter)
    client.post(reverse("tip_vote", args=[tip.pk]), {"kind": "confirm"})
    client.post(reverse("tip_vote", args=[tip.pk]), {"kind": "resolved"})
    assert list(TipVote.objects.filter(user=voter).values_list("kind", flat=True)) == ["resolved"]


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_the_authors_resolved_vote_removes_the_tip_from_the_page(client):
    resource = _resource()
    author = _student("author")
    tip = _tip(author, resource=resource, text="Water fountain out")
    client.force_login(author)
    response = client.post(reverse("tip_vote", args=[tip.pk]), {"kind": "resolved"}, follow=True)
    assert "Water fountain out" not in _main(response)


@pytest.mark.django_db
def test_voting_on_a_resolved_tip_shows_the_reason_as_a_message(client):
    resource = _resource()
    tip = _tip(_student("author"), resource=resource, status=Tip.Status.RESOLVED)
    client.force_login(_student("voter"))
    response = client.post(reverse("tip_vote", args=[tip.pk]), {"kind": "confirm"}, follow=True)
    assert "This tip has already been marked resolved." in response.content.decode()
    assert not TipVote.objects.exists()


@pytest.mark.django_db
def test_vote_redirect_never_leaves_the_site(client):
    building = _building()
    tip = _tip(_student("author"), building=building)
    client.force_login(_student("voter"))
    response = client.post(
        reverse("tip_vote", args=[tip.pk]), {"kind": "confirm", "next": "https://evil.example/"}
    )
    assert response.url == reverse("building_detail", args=[building.pk])


@pytest.mark.django_db
def test_voting_requires_sign_in_and_post(client):
    tip = _tip(_student("author"), resource=_resource())
    url = reverse("tip_vote", args=[tip.pk])
    assert reverse("login") in client.post(url, {"kind": "confirm"}).url
    client.force_login(_student("voter"))
    assert client.get(url).status_code == 405
    assert not TipVote.objects.exists()


# --- Task 8: counts and severity on the map ----------------------------------


def test_severity_puts_issue_first_then_heads_up():
    assert TIP_SEVERITY[:2] == ["issue", "heads_up"]
    assert most_severe(["recommendation", "heads_up", "availability"]) == "heads_up"
    assert most_severe(["heads_up", "issue"]) == "issue"
    assert most_severe([]) is None


@pytest.mark.django_db
def test_map_payload_tip_counts_match_active_tips_only():
    building = _building()
    room = _resource(building=building)
    lonely = _resource("Bench")
    author = _student("author")
    _tip(author, tip_type="recommendation", building=building)
    _tip(author, tip_type="heads_up", building=building, resource=room)
    _tip(author, building=building, expires_at=timezone.now() - timedelta(seconds=1))
    _tip(author, building=building, status=Tip.Status.RESOLVED)
    _tip(author, tip_type="availability", resource=room)

    payload = map_payload()
    b = next(x for x in payload["buildings"] if x["id"] == building.pk)
    r = next(x for x in payload["resources"] if x["id"] == room.pk)
    other = next(x for x in payload["resources"] if x["id"] == lonely.pk)

    # The expired and resolved issues don't count, so heads_up is the most severe.
    assert (b["tip_count"], b["top_tip_type"]) == (2, "heads_up")
    assert (r["tip_count"], r["top_tip_type"]) == (2, "heads_up")
    assert (other["tip_count"], other["top_tip_type"]) == (0, None)
    # Pin counts equal what the detail pages' Active tips heading counts.
    assert b["tip_count"] == building.tips.active().count()
    assert r["tip_count"] == room.tip_set.active().count()


@pytest.mark.django_db
def test_an_active_issue_outranks_everything_on_the_pin():
    building = _building()
    author = _student("author")
    for tip_type in ("recommendation", "accessibility", "heads_up", "issue"):
        _tip(author, tip_type=tip_type, building=building)
    by_building, _ = tip_summaries()
    assert by_building[building.pk] == {"count": 4, "top_type": "issue"}


def test_map_js_draws_tip_badges_on_pins_and_counts_in_panels():
    from resources.tests import _map_js_code

    code = _map_js_code()
    assert "tipPinHtml(r)" in code  # resource pins
    assert "tipPinHtml(b)" in code  # building pins
    # Phase 19e: resource and building panels list their tips first, under a count line.
    assert "tipsSection(r, href)" in code  # resource panel
    assert "tipsSection(b, href)" in code  # building panel
    assert "tipSummary(place)" in code

"""Phase 20c: confirm or dismiss a tip from the Explore panel. tip_vote answers JSON to the
map's fetch (Accept: application/json) and keeps redirecting for a normal form post; the map
payload carries what the arrows need; map.js draws them. Detail-page voting is unchanged."""

import json
from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from resources.models import Building, Tip, TipVote
from resources.tests import _map_js_code, _map_payload_from
from resources.tips import TIP_ALREADY_RESOLVED, TIP_EXPIRED, UNKNOWN_VOTE_KIND

pytestmark = pytest.mark.django_db
User = get_user_model()
JSON = {"HTTP_ACCEPT": "application/json"}


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def building():
    return Building.objects.create(
        name="Votehall", campus_number="9", latitude=Decimal("35.3"), longitude=Decimal("-80.7")
    )


@pytest.fixture
def author():
    return User.objects.create_user("author", password="pw")


@pytest.fixture
def tip(building, author):
    return Tip.objects.create(user=author, building=building, tip_type="issue", text="Door stuck")


@pytest.fixture
def voter(client):
    user = User.objects.create_user("voter", password="pw")
    client.force_login(user)
    return user


def vote(client, tip, kind, **extra):
    return client.post(reverse("tip_vote", args=[tip.pk]), {"kind": kind}, **extra)


# --- the JSON path ----------------------------------------------------------------------------


def test_json_confirm_returns_counts_status_and_my_vote(client, tip, voter):
    response = vote(client, tip, "confirm", **JSON)
    assert response.status_code == 200 and response["Content-Type"].startswith("application/json")
    assert json.loads(response.content) == {
        "ok": True,
        "confirm_count": 1,
        "resolved_count": 0,
        "status": "active",
        "my_vote": "confirm",
    }
    assert TipVote.objects.get(user=voter, tip=tip).kind == "confirm"


def test_json_changing_a_vote_replaces_it(client, tip, voter):
    vote(client, tip, "confirm", **JSON)
    body = json.loads(vote(client, tip, "resolved", **JSON).content)
    assert body["ok"] and (body["confirm_count"], body["resolved_count"]) == (0, 1)
    assert body["my_vote"] == "resolved" and TipVote.objects.filter(tip=tip).count() == 1


def test_json_resolved_by_the_author_closes_the_tip(client, tip, author):
    client.force_login(author)
    body = json.loads(vote(client, tip, "resolved", **JSON).content)
    assert body["ok"] is True and body["status"] == "resolved"
    tip.refresh_from_db()
    assert tip.status == Tip.Status.RESOLVED


def test_json_vote_on_a_resolved_tip_is_a_400_with_the_message(client, tip, voter):
    Tip.objects.filter(pk=tip.pk).update(status=Tip.Status.RESOLVED)
    response = vote(client, tip, "confirm", **JSON)
    body = json.loads(response.content)
    assert response.status_code == 400
    assert body["ok"] is False and body["error"] == TIP_ALREADY_RESOLVED
    assert body["status"] == "resolved" and not TipVote.objects.exists()


def test_json_vote_on_an_expired_tip_is_a_400_with_the_message(client, tip, voter):
    Tip.objects.filter(pk=tip.pk).update(expires_at=timezone.now() - timedelta(minutes=1))
    response = vote(client, tip, "confirm", **JSON)
    body = json.loads(response.content)
    assert response.status_code == 400 and body["ok"] is False and body["error"] == TIP_EXPIRED
    assert not TipVote.objects.exists()


def test_json_unknown_kind_is_a_400(client, tip, voter):
    response = vote(client, tip, "upvote", **JSON)
    assert (
        response.status_code == 400 and json.loads(response.content)["error"] == UNKNOWN_VOTE_KIND
    )


def test_a_signed_out_json_vote_is_sent_to_log_in_not_counted(client, tip):
    response = vote(client, tip, "confirm", **JSON)
    assert response.status_code == 302 and "/accounts/login/" in response["Location"]
    assert not TipVote.objects.exists()


def test_get_is_not_allowed(client, tip, voter):
    assert client.get(reverse("tip_vote", args=[tip.pk])).status_code == 405


# --- the redirect path is unchanged ---------------------------------------------------------------


def test_a_form_post_still_redirects_to_next_or_the_detail_page(client, tip, voter, building):
    response = client.post(
        reverse("tip_vote", args=[tip.pk]), {"kind": "confirm", "next": "/map/?x=1"}
    )
    assert response.status_code == 302 and response["Location"] == "/map/?x=1"
    assert TipVote.objects.get(user=voter).kind == "confirm"
    plain = vote(client, tip, "confirm")
    assert plain.status_code == 302 and plain["Location"] == reverse(
        "building_detail", args=[building.pk]
    )


def test_a_form_post_refusal_still_flashes_a_message_and_redirects(client, tip, voter):
    Tip.objects.filter(pk=tip.pk).update(status=Tip.Status.RESOLVED)
    response = vote(client, tip, "confirm")
    assert response.status_code == 302
    follow = client.get(response["Location"]).content.decode()
    assert TIP_ALREADY_RESOLVED in follow


def test_a_form_post_never_redirects_off_site(client, tip, voter, building):
    response = client.post(
        reverse("tip_vote", args=[tip.pk]), {"kind": "confirm", "next": "https://evil.example/"}
    )
    assert response["Location"] == reverse("building_detail", args=[building.pk])


# --- the payload ------------------------------------------------------------------------------


def place_tips(client, building):
    payload = _map_payload_from(client.get(reverse("map")))
    return next(b for b in payload["buildings"] if b["id"] == building.id)["tips"], payload


def test_the_payload_has_tip_ids_counts_and_the_viewers_own_vote(client, tip, voter, building):
    vote(client, tip, "confirm", **JSON)
    tips, payload = place_tips(client, building)
    assert tips == [
        {
            "id": tip.pk,
            "type": "issue",
            "label": tips[0]["label"],
            "text": "Door stuck",
            "created_at": tips[0]["created_at"],
            "expires_at": tips[0]["expires_at"],
            "confirm_count": 1,
            "resolved_count": 0,
            "my_vote": "confirm",
        }
    ]
    assert payload["tip_vote_url"] == reverse("tip_vote", args=[0])


def test_an_anonymous_payload_has_no_my_vote(client, tip, voter, building):
    vote(client, tip, "confirm", **JSON)
    client.logout()
    tips, _payload = place_tips(client, building)
    assert tips[0]["id"] == tip.pk and tips[0]["my_vote"] is None


def test_other_peoples_votes_are_not_marked_as_mine(client, tip, voter, building):
    other = User.objects.create_user("other", password="pw")
    TipVote.objects.create(user=other, tip=tip, kind="resolved")
    tips, _ = place_tips(client, building)
    assert tips[0]["my_vote"] is None and tips[0]["resolved_count"] == 1


# --- map.js ---------------------------------------------------------------------------------------


def test_map_js_draws_the_arrows_with_labels_and_the_json_call():
    code = _map_js_code()
    assert 'kind: "confirm"' in code and 'kind: "resolved"' in code
    assert 'label: "Still true"' in code and 'label: "No longer true"' in code
    assert '"aria-label"' in code and "aria-pressed" in code
    assert 'Accept: "application/json"' in code and "data.tip_vote_url" in code
    assert 'body: "kind=" + kind' in code and 'tip.my_vote === v.kind ? "clear" : v.kind' in code
    # Signed out: links to log in that return to this page.
    assert 'data.login_url + "?next=" + next' in code
    # A resolved tip leaves the panel; a refusal shows inline.
    assert "removeTipFromPlace" in code and "cc-vote-error" in code


def test_the_vote_buttons_are_at_least_44px():
    from pathlib import Path

    from django.conf import settings

    # The vote control's CSS is shared with the detail pages (Phase 20e), so it lives in site.css.
    css = (Path(settings.BASE_DIR) / "static" / "css" / "site.css").read_text("utf-8")
    # About 30px with a mouse; 44px on touch (Phase 20g).
    block = css[css.index(".cc-vote-btn {") :]
    assert "min-height: 1.9rem" in block[: block.index("}")]
    coarse = css[css.index("@media (pointer: coarse) {\n  .cc-vote-btn") :]
    coarse = coarse[: coarse.index("}\n}") + 3]
    assert "min-width: 2.75rem" in coarse and "min-height: 2.75rem" in coarse


def test_detail_page_voting_is_unchanged(client, tip, voter, building):
    html = client.get(reverse("building_detail", args=[building.pk])).content.decode()
    assert f'action="{reverse("tip_vote", args=[tip.pk])}"' in html
    assert 'name="kind" value="confirm"' in html and 'name="kind" value="resolved"' in html

"""Phase 20f C: clicking your own highlighted arrow removes your vote (kind=clear), and one user
can never extend a tip's expiry more than once, however they switch, clear, re-vote or double
submit."""

import threading
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from django.conf import settings as django_settings
from django.contrib.auth import get_user_model
from django.db import connections
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from resources.models import Building, Tip, TipVote
from resources.tips import CLEAR_VOTE, TIP_CONFIRM_EXTENSION, TIP_RESOLVE_THRESHOLD, cast_vote

pytestmark = pytest.mark.django_db
User = get_user_model()
JSON = {"HTTP_ACCEPT": "application/json"}
EXT = TIP_CONFIRM_EXTENSION[Tip.TipType.AVAILABILITY]
ROOT = Path(django_settings.BASE_DIR)


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def building():
    return Building.objects.create(
        name="Clearhall", campus_number="3", latitude=Decimal("35.3"), longitude=Decimal("-80.7")
    )


@pytest.fixture
def tip(building):
    author = User.objects.create_user("author")
    tip = Tip.objects.create(
        user=author,
        building=building,
        tip_type="availability",
        availability_signal="moderate",
    )
    Tip.objects.filter(pk=tip.pk).update(expires_at=timezone.now() + timedelta(hours=1))
    tip.refresh_from_db()
    return tip


def user(name):
    return User.objects.create_user(name, password="pw")


def gained(tip, start):
    tip.refresh_from_db()
    return tip.expires_at - start


# --- clear ------------------------------------------------------------------------------------------


def test_clear_removes_your_vote_and_returns_none(tip):
    me = user("me")
    cast_vote(user=me, tip=tip, kind="resolved")
    assert cast_vote(user=me, tip=tip, kind=CLEAR_VOTE) is None
    assert not TipVote.objects.filter(user=me, tip=tip).exists()


def test_clearing_with_no_vote_is_a_quiet_no_op(tip):
    me = user("me")
    start = tip.expires_at
    assert cast_vote(user=me, tip=tip, kind=CLEAR_VOTE) is None
    assert gained(tip, start) == timedelta(0) and not TipVote.objects.exists()


def test_clear_is_refused_on_a_resolved_or_expired_tip(tip):
    from django.core.exceptions import ValidationError

    me = user("me")
    Tip.objects.filter(pk=tip.pk).update(status=Tip.Status.RESOLVED)
    with pytest.raises(ValidationError):
        cast_vote(user=me, tip=tip, kind=CLEAR_VOTE)
    Tip.objects.filter(pk=tip.pk).update(
        status="active", expires_at=timezone.now() - timedelta(minutes=1)
    )
    with pytest.raises(ValidationError):
        cast_vote(user=me, tip=tip, kind=CLEAR_VOTE)


def test_json_clear_returns_my_vote_null_and_updated_counts(client, tip):
    me = user("me")
    client.force_login(me)
    client.post(reverse("tip_vote", args=[tip.pk]), {"kind": "confirm"}, **JSON)
    response = client.post(reverse("tip_vote", args=[tip.pk]), {"kind": "clear"}, **JSON)
    body = response.json()
    assert response.status_code == 200 and body["ok"] is True and body["my_vote"] is None
    assert (body["confirm_count"], body["resolved_count"]) == (0, 0)


def test_a_form_post_of_clear_redirects_like_any_vote(client, tip, building):
    client.force_login(user("me"))
    client.post(reverse("tip_vote", args=[tip.pk]), {"kind": "confirm"})
    response = client.post(reverse("tip_vote", args=[tip.pk]), {"kind": "clear", "next": "/map/"})
    assert response.status_code == 302 and response["Location"] == "/map/"
    # The cleared vote had extended the tip, so it is kept as a "cleared" row: it is no vote.
    assert not TipVote.objects.filter(kind__in=["confirm", "resolved"]).exists()


def test_clearing_a_resolved_vote_just_removes_it(tip):
    me = user("me")
    cast_vote(user=me, tip=tip, kind="resolved")
    cast_vote(user=me, tip=tip, kind=CLEAR_VOTE)
    tip.refresh_from_db()
    assert tip.status == Tip.Status.ACTIVE and not TipVote.objects.exists()


# --- one extension per user ---------------------------------------------------------------------------


def test_one_confirm_extends_once(tip):
    start = tip.expires_at
    cast_vote(user=user("a"), tip=tip, kind="confirm")
    assert gained(tip, start) == EXT


def test_repeating_a_confirm_does_not_extend_again(tip):
    me, start = user("me"), tip.expires_at
    for _ in range(5):
        cast_vote(user=me, tip=tip, kind="confirm")
    assert gained(tip, start) == EXT


def test_switching_confirm_and_resolved_never_leaves_more_than_one_extension(tip):
    me, start = user("me"), tip.expires_at
    for kind in ("confirm", "resolved", "confirm", "resolved", "confirm", "resolved", "confirm"):
        cast_vote(user=me, tip=tip, kind=kind)
    assert gained(tip, start) == EXT  # ends on confirm: one extension
    cast_vote(user=me, tip=tip, kind="resolved")
    assert gained(tip, start) == EXT  # the extension was earned once and is not taken back


def test_clearing_and_re_voting_never_stacks(tip):
    me, start = user("me"), tip.expires_at
    for _ in range(4):
        cast_vote(user=me, tip=tip, kind="confirm")
        cast_vote(user=me, tip=tip, kind=CLEAR_VOTE)
    assert gained(tip, start) == EXT  # the first confirm extended; the others could not
    cast_vote(user=me, tip=tip, kind="confirm")
    assert gained(tip, start) == EXT


def test_different_users_each_extend_once(tip):
    start = tip.expires_at
    for name in ("a", "b", "c"):
        who = user(name)
        cast_vote(user=who, tip=tip, kind="confirm")
        cast_vote(user=who, tip=tip, kind="confirm")  # a repeat does nothing
    assert gained(tip, start) == EXT * 3


def test_a_resolved_first_vote_then_confirm_extends_once(tip):
    me, start = user("me"), tip.expires_at
    cast_vote(user=me, tip=tip, kind="resolved")
    assert gained(tip, start) == timedelta(0)
    cast_vote(user=me, tip=tip, kind="confirm")
    cast_vote(user=me, tip=tip, kind="confirm")
    assert gained(tip, start) == EXT


def test_a_type_with_no_expiry_is_unaffected(building):
    author = User.objects.create_user("auth2")
    tip = Tip.objects.create(user=author, building=building, tip_type="recommendation", text="Nice")
    me = user("me")
    for kind in ("confirm", "resolved", "confirm", CLEAR_VOTE):
        cast_vote(user=me, tip=tip, kind=kind)
    tip.refresh_from_db()
    assert tip.expires_at is None


def test_the_resolve_threshold_still_counts_distinct_users(tip):
    for i in range(TIP_RESOLVE_THRESHOLD):
        cast_vote(user=user(f"v{i}"), tip=tip, kind="resolved")
    tip.refresh_from_db()
    assert tip.status == Tip.Status.RESOLVED


# --- a rapid double submit ----------------------------------------------------------------------------


def test_two_confirms_posted_back_to_back_extend_once(client, tip):
    me = user("me")
    client.force_login(me)
    start = tip.expires_at
    url = reverse("tip_vote", args=[tip.pk])
    for _ in range(2):
        assert client.post(url, {"kind": "confirm"}, **JSON).json()["ok"] is True
    assert gained(tip, start) == EXT and TipVote.objects.filter(user=me).count() == 1


@pytest.mark.django_db(transaction=True)
def test_two_simultaneous_confirms_extend_once(tip):
    me = user("me")
    start = tip.expires_at
    url = reverse("tip_vote", args=[tip.pk])
    barrier = threading.Barrier(2)
    results = []

    def send():
        try:
            http = Client()
            http.force_login(me)
            barrier.wait()
            results.append(http.post(url, {"kind": "confirm"}, **JSON).status_code)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=send) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert results == [200, 200]
    assert gained(tip, start) == EXT and TipVote.objects.filter(user=me).count() == 1


# --- the arrows -------------------------------------------------------------------------------------------


def test_your_highlighted_arrow_posts_clear_and_the_other_posts_its_kind(client, tip, building):
    me = user("me")
    client.force_login(me)
    TipVote.objects.create(user=me, tip=tip, kind="confirm")
    html = client.get(reverse("building_detail", args=[building.pk])).content.decode()
    import re

    up = re.search(r"<button[^>]*cc-vote-btn--up[^>]*>", html).group(0)
    down = re.search(r"<button[^>]*cc-vote-btn--down[^>]*>", html).group(0)
    assert 'value="clear"' in up and 'aria-pressed="true"' in up
    assert 'value="resolved"' in down and 'aria-pressed="false"' in down


def test_the_scripts_send_one_vote_per_click_with_a_lockout_and_clear_on_your_own_arrow():
    detail = (ROOT / "static/resources/tip-votes.js").read_text("utf-8")
    explore = (ROOT / "static/resources/map.js").read_text("utf-8")
    assert "LOCKOUT_MS" in detail and "form.dataset.sending" in detail and "lockThenFree" in detail
    assert 'pair[0].value = mine ? "clear" : pair[1]' in detail
    assert "LOCKOUT_MS" in explore and "if (button.disabled || sending) return;" in explore
    assert 'tip.my_vote === v.kind ? "clear" : v.kind' in explore

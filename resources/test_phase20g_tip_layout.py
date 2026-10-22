"""Phase 20g: the tip row. One header line (type pill, age and expiry, a compact horizontal vote
pill at the right) with the tip text full width below; no tall left vote column. aria-labels,
aria-pressed, the no-JavaScript form and the signed-out read-only view are kept."""

import re
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from django.conf import settings as django_settings
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from resources.models import Building, Tip, TipVote
from resources.tests import _map_payload_from

pytestmark = pytest.mark.django_db
User = get_user_model()
ROOT = Path(django_settings.BASE_DIR)
SITE = (ROOT / "static/css/site.css").read_text("utf-8")


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def building():
    return Building.objects.create(
        name="Layouthall", campus_number="2", latitude=Decimal("35.3"), longitude=Decimal("-80.7")
    )


@pytest.fixture
def tip(building):
    author = User.objects.create_user("author")
    tip = Tip.objects.create(user=author, building=building, tip_type="issue", text="Door stuck")
    Tip.objects.filter(pk=tip.pk).update(expires_at=timezone.now() + timedelta(days=4))
    tip.refresh_from_db()
    return tip


def row_html(client, building):
    html = client.get(reverse("building_detail", args=[building.pk])).content.decode()
    start = html.index('<li class="cc-tip-item">')
    return html[start : html.index("</li>", start)]


@pytest.fixture
def signed_in(client):
    me = User.objects.create_user("voter", password="pw")
    client.force_login(me)
    return me


def test_the_row_has_a_header_line_then_the_text_full_width(client, tip, building, signed_in):
    row = row_html(client, building)
    head = row[row.index('<div class="cc-tip-head">') :]
    head = head[: head.index('<p class="cc-tip-copy">')]
    assert head.index("cc-tip-badge") < head.index("cc-tip-meta") < head.index("cc-votes")
    assert re.search(r'cc-tip-meta">[^<]*ago · expires in', row)
    assert row.index("cc-votes") < row.index('<p class="cc-tip-copy">Door stuck</p>')
    assert "cc-tip-body" not in row  # the old two-column body is gone


def test_the_pill_is_horizontal_up_count_down_with_resolved_only_above_zero(
    client, tip, building, signed_in
):
    TipVote.objects.create(user=User.objects.create_user("other"), tip=tip, kind="resolved")
    row = row_html(client, building)
    up, count, down = (
        row.index("cc-vote-btn--up"),
        row.index("data-confirm-count"),
        row.index("cc-vote-btn--down"),
    )
    assert up < count < down
    assert 'data-resolved-count aria-hidden="true">1<' in row[down:]
    TipVote.objects.all().delete()
    assert "data-resolved-count" not in row_html(client, building)


def test_the_accessible_names_and_pressed_state_are_kept(client, tip, building, signed_in):
    TipVote.objects.create(user=signed_in, tip=tip, kind="confirm", extended_expiry=True)
    row = row_html(client, building)
    assert 'aria-label="Still true (1 confirmed)"' in row
    assert 'aria-label="No longer true (0 marked resolved)"' in row
    up = re.search(r"<button[^>]*cc-vote-btn--up[^>]*>", row).group(0)
    assert 'aria-pressed="true"' in up and "cc-vote-btn--mine" in up


def test_the_arrows_are_still_submit_buttons_in_a_real_form(client, tip, building, signed_in):
    row = row_html(client, building)
    form = row[row.index("<form") : row.index("</form>")]
    assert (
        f'action="{reverse("tip_vote", args=[tip.pk])}"' in form and "csrfmiddlewaretoken" in form
    )
    assert form.count('type="submit"') == 2


def test_signed_out_is_the_read_only_pill_with_the_counts(client, tip, building):
    TipVote.objects.create(user=User.objects.create_user("a"), tip=tip, kind="confirm")
    row = row_html(client, building)
    assert "cc-votes--readonly" in row and "<button" not in row and "<form" not in row
    assert "1<span" in row


def test_the_pill_is_30px_with_a_mouse_and_44px_on_touch():
    base = SITE[SITE.index(".cc-vote-btn {") :]
    assert "min-height: 1.9rem" in base[: base.index("}")]  # 30.4px
    assert "min-height: 1.9rem" in SITE[SITE.index(".cc-votes--readonly {") :][:300]
    coarse = SITE[SITE.index("@media (pointer: coarse) {\n  .cc-vote-btn") :]
    coarse = coarse[: coarse.index("}\n}") + 3]
    assert "min-width: 2.75rem" in coarse and "min-height: 2.75rem" in coarse


def test_the_tall_left_column_and_its_padding_are_gone():
    assert ".cc-tipcard .cc-row-end" not in SITE and ".cc-tipcard .cc-inline-form" not in SITE
    assert (
        "flex-direction: column;\n  align-items: center;\n  gap: 0.15rem;\n  min-width: 2.75rem"
        not in SITE
    )
    item = SITE[SITE.index(".cc-tip-item {") :]
    assert "display: block;" in item[: item.index("}")]


def test_the_explore_panel_row_has_the_same_header_line_and_full_width_text():
    code = (ROOT / "static/resources/map.js").read_text("utf-8")
    row = code[code.index('el("li", { className: "cc-tip-row"') :][:700]
    assert row.index("cc-tip-head") < row.index("cc-tip-badge") < row.index("cc-tip-meta")
    assert row.index("tipVoteControls(tip, place)") < row.index("cc-tip-copy")
    assert "expiresText(tip.expires_at)" in row
    assert 'className: "cc-votes-form"' in code  # the same pill classes as the detail pages


def test_the_map_payload_gives_each_panel_tip_its_expiry(client, tip, building):
    payload = _map_payload_from(client.get(reverse("map")))
    entry = next(b for b in payload["buildings"] if b["id"] == building.id)["tips"][0]
    assert entry["expires_at"] and entry["expires_at"].startswith("20")

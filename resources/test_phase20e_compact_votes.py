"""Phase 20e: the compact vertical vote control on the resource and building pages. Real submit
buttons in the existing form (voting works without JavaScript), labelled with their counts, your
own vote filled, the resolved count only when above zero, and counts only when signed out. The
class names are the Explore panel's. Vote logic, models and URLs are unchanged."""

import re
from decimal import Decimal
from pathlib import Path

import pytest
from django.conf import settings as django_settings
from django.contrib.auth import get_user_model
from django.urls import reverse

from resources.models import Building, Resource, Tip, TipVote
from resources.tip_display import tips_for_page

pytestmark = pytest.mark.django_db
User = get_user_model()
ROOT = Path(django_settings.BASE_DIR)


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def place():
    building = Building.objects.create(
        name="Votehall", campus_number="7", latitude=Decimal("35.3"), longitude=Decimal("-80.7")
    )
    resource = Resource.objects.create(
        name="Votelounge", building=building, latitude=Decimal("35.3"), longitude=Decimal("-80.7")
    )
    return building, resource


@pytest.fixture
def tip(place):
    author = User.objects.create_user("author", password="pw")
    return Tip.objects.create(user=author, resource=place[1], tip_type="issue", text="Door stuck")


def pages(place):
    building, resource = place
    return {
        "resource": reverse("resource_detail", args=[resource.pk]),
        "building": reverse("building_detail", args=[building.pk]),
    }


@pytest.fixture
def both_pages(place, tip):
    """The same tip is shown on the resource page; give the building its own for that page."""
    Tip.objects.create(
        user=tip.user, building=place[0], tip_type="issue", text="Building door stuck"
    )
    return pages(place)


def votes_block(html):
    start = html.index("cc-tip-list")
    return html[start : html.index("</ul>", start)]


@pytest.mark.parametrize("which", ["resource", "building"])
def test_signed_in_each_arrow_is_a_real_submit_button_in_the_form(client, both_pages, place, which):
    client.force_login(User.objects.create_user("voter", password="pw"))
    html = votes_block(client.get(both_pages[which]).content.decode())
    form = html[html.index("<form") : html.index("</form>")]
    assert 'action="/tips/' in form and 'method="post"' in form and "csrfmiddlewaretoken" in form
    assert len(re.findall(r'<button type="submit" name="kind" value="confirm"', form)) == 1
    assert len(re.findall(r'<button type="submit" name="kind" value="resolved"', form)) == 1
    assert 'name="next"' in form


@pytest.mark.parametrize("which", ["resource", "building"])
def test_labels_and_tooltips_carry_the_counts(client, both_pages, place, tip, which):
    tips_on_page = (
        Tip.objects.filter(resource=place[1])
        if which == "resource"
        else Tip.objects.filter(building=place[0])
    )
    target = tips_on_page.get()
    for name in ("a", "b"):
        TipVote.objects.create(user=User.objects.create_user(name), tip=target, kind="confirm")
    TipVote.objects.create(user=User.objects.create_user("c"), tip=target, kind="resolved")
    client.force_login(User.objects.create_user("voter", password="pw"))
    html = votes_block(client.get(both_pages[which]).content.decode())
    assert 'aria-label="Still true (2 confirmed)" title="Still true (2 confirmed)"' in html
    assert (
        'aria-label="No longer true (1 marked resolved)" title="No longer true (1 marked resolved)"'
        in html
    )
    assert 'data-confirm-count aria-hidden="true">2<' in html


def test_the_resolved_count_shows_only_above_zero(client, place, tip):
    client.force_login(User.objects.create_user("voter", password="pw"))
    url = pages(place)["resource"]
    assert "data-resolved-count" not in client.get(url).content.decode()
    TipVote.objects.create(user=User.objects.create_user("c"), tip=tip, kind="resolved")
    html = client.get(url).content.decode()
    down = html[html.index("cc-vote-btn--down") :]
    assert 'data-resolved-count aria-hidden="true">1<' in down[: down.index("</button>")]


@pytest.mark.parametrize("which", ["resource", "building"])
def test_your_own_vote_is_the_filled_arrow(client, both_pages, place, tip, which):
    target = (
        Tip.objects.get(resource=place[1])
        if which == "resource"
        else Tip.objects.get(building=place[0])
    )
    me = User.objects.create_user("voter", password="pw")
    TipVote.objects.create(user=me, tip=target, kind="resolved")
    client.force_login(me)
    html = votes_block(client.get(both_pages[which]).content.decode())
    up = re.search(r"<button[^>]*cc-vote-btn--up[^>]*>", html).group(0)
    down = re.search(r"<button[^>]*cc-vote-btn--down[^>]*>", html).group(0)
    assert "cc-vote-btn--mine" in down and 'aria-pressed="true"' in down
    assert "cc-vote-btn--mine" not in up and 'aria-pressed="false"' in up
    css = (ROOT / "static" / "css" / "site.css").read_text("utf-8")
    assert re.search(r"\.cc-vote-btn--mine svg\s*\{\s*fill: currentColor", css)  # the filled arrow


def test_someone_elses_vote_is_not_marked_as_mine(client, place, tip):
    TipVote.objects.create(user=User.objects.create_user("other"), tip=tip, kind="confirm")
    client.force_login(User.objects.create_user("voter", password="pw"))
    html = client.get(pages(place)["resource"]).content.decode()
    assert "cc-vote-btn--mine" not in html


@pytest.mark.parametrize("which", ["resource", "building"])
def test_signed_out_shows_counts_no_buttons_and_a_sign_in_link(
    client, both_pages, place, tip, which
):
    target = (
        Tip.objects.get(resource=place[1])
        if which == "resource"
        else Tip.objects.get(building=place[0])
    )
    TipVote.objects.create(user=User.objects.create_user("a"), tip=target, kind="confirm")
    TipVote.objects.create(user=User.objects.create_user("b"), tip=target, kind="resolved")
    html = client.get(both_pages[which]).content.decode()
    block = votes_block(html)
    assert "cc-votes--readonly" in block and "cc-vote-btn" not in block and "<button" not in block
    assert '1<span class="cc-visually-hidden"> confirmed' in block
    assert "marked resolved" in block  # the resolved count, since it is above zero
    tail = html[html.index("</ul>", html.index("cc-tip-list")) :]
    assert "Sign in to vote" in tail and "/accounts/login/?next=" in tail
    assert reverse("tip_vote", args=[target.pk]) not in html


def test_signed_out_with_no_resolved_votes_shows_only_the_confirmed_count(client, place, tip):
    html = votes_block(client.get(pages(place)["resource"]).content.decode())
    assert "marked resolved" not in html and html.count("cc-vote-static") == 1


def test_voting_still_works_without_javascript(client, place, tip):
    me = User.objects.create_user("voter", password="pw")
    client.force_login(me)
    url = pages(place)["resource"]
    response = client.post(reverse("tip_vote", args=[tip.pk]), {"kind": "confirm", "next": url})
    assert response.status_code == 302 and response["Location"] == url
    assert 'aria-pressed="true"' in client.get(url).content.decode()
    assert TipVote.objects.get(user=me, tip=tip).kind == "confirm"


def test_tips_for_page_adds_my_vote_in_the_same_query(place, tip, django_assert_num_queries):
    me = User.objects.create_user("voter")
    TipVote.objects.create(user=me, tip=tip, kind="confirm")
    with django_assert_num_queries(1):
        (row,) = tips_for_page(Tip.objects.filter(resource=place[1]), viewer=me)
    assert row.my_vote == "confirm" and row.confirm_count == 1
    (anonymous,) = tips_for_page(Tip.objects.filter(resource=place[1]))
    assert not hasattr(anonymous, "my_vote")


def test_the_markup_and_classes_match_the_explore_panel_and_stay_44px():
    shared = ("cc-votes", "cc-vote-btn", "cc-vote-btn--mine", "cc-vote-count", "cc-vote-error")
    template = (ROOT / "resources/templates/resources/_tip_votes.html").read_text("utf-8")
    script = (ROOT / "static/resources/map.js").read_text("utf-8")
    for name in shared:
        assert name in template and name in script, name
    css = (ROOT / "static/css/site.css").read_text("utf-8")
    block = css[css.index(".cc-vote-btn {") :]
    assert "min-height: 1.9rem" in block[: block.index("}")]  # about 30px with a mouse
    coarse = css[css.index("@media (pointer: coarse) {\n  .cc-vote-btn") :]
    coarse = coarse[: coarse.index("}\n}") + 3]
    assert "min-width: 2.75rem" in coarse and "min-height: 2.75rem" in coarse  # 44px on touch
    assert ".cc-vote-btn {" not in (ROOT / "static/css/map.css").read_text("utf-8")  # one source


@pytest.mark.parametrize("which", ["resource", "building"])
def test_the_pages_load_the_enhancement_and_it_falls_back_to_a_plain_post(
    client, place, tip, which
):
    html = client.get(pages(place)[which]).content.decode()
    assert "resources/tip-votes.js" in html
    code = (ROOT / "static/resources/tip-votes.js").read_text("utf-8")
    assert 'Accept: "application/json"' in code and "requestSubmit" in code
    assert 'form.dataset.plain = "1"' in code

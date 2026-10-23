"""Phase 20l: Club register (docs/redesign/Club-Register.dc.html): the same one field and POST, plus
the steps and the person's own pending requests."""

import re

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from resources.models import Club

pytestmark = pytest.mark.django_db
User = get_user_model()
URL = "club_register"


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


def get(client):
    response = client.get(reverse(URL))
    assert response.status_code == 200
    return response.content.decode()


def pending_names(html):
    side = html[html.index('id="reg-pending"') :]
    return re.findall(r"<strong>([^<]+)</strong>", side)


def test_the_page_keeps_its_one_field_and_post_target(client, me):
    html = get(client)
    form = html[
        html.index('<form method="post" class="cc-card cc-reg-form"') : html.index("</form>")
    ]
    assert "action=" not in form  # posts to this same URL
    assert re.findall(r'<input[^>]*name="(\w+)"', form) == ["csrfmiddlewaretoken", "name"]
    assert 'for="id_name">Club name</label>' in form and 'aria-describedby="club-name-help"' in form
    assert 'id="club-name-help"' in form and "Submit for approval" in form


def test_it_has_a_breadcrumb_the_president_note_and_the_three_steps(client, me):
    html = get(client)
    assert (
        f'<a href="{reverse("club_list")}">Clubs</a>' in html and "<li>Register a club</li>" in html
    )
    assert "You become the club's <b>President</b> once it is approved." in html
    start = html.index('class="cc-reg-steps"')
    steps = html[start : html.index("</ol>", start)]
    assert re.findall(r"<strong>([^<]+)</strong>", steps) == ["Submit", "Admin review", "Approved"]


def test_it_promises_no_review_time_and_no_notification(client, me):
    page = get(client)
    main = page[page.index('<section class="cc-page cc-reg">') :]
    assert "within a few days" not in main and "notification" not in main.lower()


def test_posting_still_creates_a_pending_club_and_goes_home(client, me):
    response = client.post(reverse(URL), {"name": "Niner Astronomy Society"})
    assert response.status_code == 302 and response["Location"] == reverse("landing")
    club = Club.objects.get(name="Niner Astronomy Society")
    assert club.status == Club.Status.PENDING and club.submitted_by == me


def test_a_duplicate_name_is_still_an_error_next_to_the_field(client, me):
    Club.objects.create(name="Chess Club", status=Club.Status.APPROVED)
    response = client.post(reverse(URL), {"name": "chess club"})
    html = response.content.decode()
    assert response.status_code == 200 and "A club with this name already exists." in html
    assert html.index("club-name-help") < html.index("A club with this name already exists.")
    assert Club.objects.count() == 1


def test_a_blank_name_is_refused_and_keeps_the_page(client, me):
    response = client.post(reverse(URL), {"name": "   "})
    assert response.status_code == 200 and Club.objects.count() == 0


def test_the_pending_list_shows_only_my_pending_clubs_newest_first(client, me):
    other = User.objects.create_user("other")
    Club.objects.create(name="First Try", status=Club.Status.PENDING, submitted_by=me)
    Club.objects.create(name="Second Try", status=Club.Status.PENDING, submitted_by=me)
    Club.objects.create(name="Approved Already", status=Club.Status.APPROVED, submitted_by=me)
    Club.objects.create(name="Turned Down", status=Club.Status.REJECTED, submitted_by=me)
    Club.objects.create(name="Someone Elses", status=Club.Status.PENDING, submitted_by=other)
    html = get(client)
    assert pending_names(html) == ["Second Try", "First Try"]
    assert html.count('cc-pill cc-pill--warn">Pending<') == 2
    assert ">ST<" in html and ">FT<" in html and "Submitted " in html


def test_with_nothing_pending_the_card_says_so(client, me):
    assert "You have no clubs waiting for approval." in get(client)


def test_the_pending_list_also_shows_on_an_invalid_post(client, me):
    Club.objects.create(name="Waiting", status=Club.Status.PENDING, submitted_by=me)
    html = client.post(reverse(URL), {"name": ""}).content.decode()
    assert pending_names(html) == ["Waiting"]


def test_a_signed_out_visitor_is_still_sent_to_sign_in(client):
    response = client.get(reverse(URL))
    assert response.status_code == 302 and response["Location"].startswith(reverse("login"))


def test_a_whole_form_error_such_as_the_weekly_limit_is_shown_above_the_field(client, me):
    from resources.rate_limit import SUBMISSION_CAP

    for number in range(SUBMISSION_CAP):
        Club.objects.create(name=f"Club {number}", status=Club.Status.PENDING, submitted_by=me)
    response = client.post(reverse(URL), {"name": "One Too Many"})
    html = response.content.decode()
    form = html[html.index('class="cc-card cc-reg-form"') :]
    assert response.status_code == 200 and 'class="errorlist" role="alert"' in form
    assert form.index('role="alert"') < form.index('id="club-name-help"')
    assert not Club.objects.filter(name="One Too Many").exists()

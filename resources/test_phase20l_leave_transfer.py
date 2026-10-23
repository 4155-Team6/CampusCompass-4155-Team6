"""Phase 20l: Leave club and Transfer presidency (docs/redesign/Club-Leave-Transfer.dc.html): the
president branch and the no-candidates branch stay, with the same forms and POST targets."""

import re

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from resources.clubs import add_member
from resources.models import ClubMembership
from resources.test_phase19i_my_clubs import make_club

pytestmark = pytest.mark.django_db
User = get_user_model()


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def member(club, founder, username, title="Member", **names):
    user = User.objects.create_user(username=username, password="pw", **names)
    add_member(actor=founder, club=club, user=user, role=club.roles.get(title=title))
    return user


def leave(client, club, viewer):
    client.force_login(viewer)
    return client.get(reverse("club_leave_confirm", args=[club.pk]))


def transfer(client, club, viewer):
    client.force_login(viewer)
    return client.get(reverse("club_transfer", args=[club.pk]))


# ---- Leave ----------------------------------------------------------------------------------


def test_the_president_sees_the_warning_and_the_transfer_link():
    from django.test import Client

    club, president = make_club("Robotics")
    html = leave(Client(), club, president).content.decode()
    assert "<h1>Leave Robotics?</h1>" in html
    assert 'class="cc-leave-warning" role="note"' in html
    assert "You're President. Leaving removes your role right away" in html
    assert (
        f'href="{reverse("club_transfer", args=[club.pk])}">Transfer presidency</a> first' in html
    )


@pytest.mark.parametrize(
    "title,line", [("Officer", "You're Officer."), ("Member", "You're Member.")]
)
def test_everyone_else_sees_only_their_standing(client, title, line):
    club, founder = make_club("Robotics")
    user = member(club, founder, "someone", title)
    html = leave(client, club, user).content.decode()
    assert line in html and "You can ask to join again later." in html
    assert "cc-leave-warning" not in html and "Transfer presidency" not in html


def test_a_member_with_no_role_is_told_they_are_a_member(client):
    club, founder = make_club("Robotics")
    user = User.objects.create_user("roleless", password="pw")
    ClubMembership.objects.create(user=user, club=club, role=None, status="active")
    assert "You're a member." in leave(client, club, user).content.decode()


def test_the_form_posts_to_club_leave_with_a_danger_button_and_a_stay_link(client):
    club, founder = make_club("Robotics")
    user = member(club, founder, "someone")
    html = leave(client, club, user).content.decode()
    form = html[html.index('<form method="post"') : html.index("</form>")]
    assert f'action="{reverse("club_leave", args=[club.pk])}"' in form
    assert '<button type="submit" class="cc-button cc-button--danger">Leave club</button>' in form
    assert f'href="{reverse("club_detail", args=[club.pk])}">Stay in the club</a>' in form


def test_confirming_still_leaves_the_club(client):
    club, founder = make_club("Robotics")
    user = member(club, founder, "someone")
    client.force_login(user)
    assert client.post(reverse("club_leave", args=[club.pk])).status_code == 302
    assert ClubMembership.objects.get(user=user, club=club).status == "removed"


def test_someone_who_is_not_an_active_member_goes_to_the_club_page(client):
    club, _ = make_club("Robotics")
    outsider = User.objects.create_user("outsider", password="pw")
    response = leave(client, club, outsider)
    assert response.status_code == 302 and response["Location"] == reverse(
        "club_detail", args=[club.pk]
    )


# ---- Transfer ---------------------------------------------------------------------------------


def candidates(html):
    return re.findall(r'<span class="cc-tcand-name">([^<]+)</span>', html)


def test_the_candidates_are_the_other_active_members_with_initials_and_roles(client):
    club, president = make_club("Robotics")
    member(club, president, "tre", "Officer", first_name="Tre", last_name="Jackson")
    member(club, president, "duyen", "Member", first_name="Duyen", last_name="Nguyen")
    pending = User.objects.create_user("asker", password="pw")
    ClubMembership.objects.create(user=pending, club=club, status="requested")
    html = transfer(client, club, president).content.decode()
    assert candidates(html) == ["Tre Jackson", "Duyen Nguyen"]
    assert ">TJ<" in html and ">DN<" in html
    assert re.search(
        r'cc-tcand-name">Tre Jackson</span>\s*<span class="cc-muted">Officer</span>', html
    )
    assert "asker" not in html and "Hand the presidency to another active member." in html


def test_the_form_posts_new_president_as_a_required_radio_to_the_submit_view(client):
    club, president = make_club("Robotics")
    other = member(club, president, "tre", "Officer")
    html = transfer(client, club, president).content.decode()
    form = html[html.index('<form method="post"') : html.index("</form>")]
    assert f'action="{reverse("club_transfer_submit", args=[club.pk])}"' in form
    assert f'type="radio" name="new_president" value="{other.pk}" required' in form
    assert "Transfer presidency</button>" in form
    assert f'href="{reverse("club_detail", args=[club.pk])}#manage">Back to the club' in form


def test_the_text_says_the_outgoing_president_becomes_a_member(client):
    club, president = make_club("Robotics")
    member(club, president, "tre")
    assert "You'll become a regular member." in transfer(client, club, president).content.decode()
    client.post(
        reverse("club_transfer_submit", args=[club.pk]),
        {"new_president": User.objects.get(username="tre").pk},
    )
    assert ClubMembership.objects.get(user=president, club=club).role.rank == 5


def test_with_nobody_to_hand_it_to_the_page_says_so_and_has_no_form(client):
    club, president = make_club("Robotics")
    html = transfer(client, club, president).content.decode()
    assert "There are no other active members to hand the presidency to." in html
    assert "<form" not in html.split("<main")[1] and 'name="new_president"' not in html
    assert f'href="{reverse("club_detail", args=[club.pk])}#manage">Back to the club' in html


def test_only_the_president_can_open_the_page(client):
    club, president = make_club("Robotics")
    officer = member(club, president, "tre", "Officer")
    assert transfer(client, club, officer).status_code == 403
    outsider = User.objects.create_user("outsider", password="pw")
    assert transfer(client, club, outsider).status_code == 403

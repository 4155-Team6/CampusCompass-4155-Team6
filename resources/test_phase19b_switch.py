"""Phase 19b: the Events | Study groups switch (phones only; wide screens have Study
groups in the top bar) and where Friends went: a link on the Study groups page."""

import re
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse

SITE = (Path(settings.BASE_DIR) / "static" / "css" / "site.css").read_text("utf-8")

_PLAIN_STATIC_STORAGE = override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
)


def student(name="switchstudent"):
    return get_user_model().objects.create_user(username=name)


def block(css, header):
    open_at = css.index("{", css.index(header))
    depth, i = 1, open_at + 1
    while depth:
        depth += {"{": 1, "}": -1}.get(css[i], 0)
        i += 1
    return css[open_at + 1 : i - 1]


def switch(content):
    start = content.index('<nav class="cc-switch"')
    return content[start : content.index("</nav>", start)]


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
@pytest.mark.parametrize("url_name,current", [("events", "Events"), ("study", "Study groups")])
def test_events_and_study_pages_carry_the_events_study_groups_switch(client, url_name, current):
    html = switch(client.get(reverse(url_name)).content.decode())
    anchors = re.findall(r'<a href="([^"]+)"( aria-current="page")?>([^<]+)</a>', html)
    assert [(href, label) for href, _, label in anchors] == [
        ("/events/", "Events"),
        ("/study/", "Study groups"),
    ]
    assert [label for _, is_current, label in anchors if is_current] == [current]


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_friends_is_a_link_on_the_study_groups_page_for_signed_in_students_only(client):
    url = reverse("study")
    signed_out = client.get(url).content.decode()
    assert 'href="/friends/"' not in signed_out
    client.force_login(student())
    signed_in = client.get(url).content.decode()
    assert re.search(r'<a class="cc-link" href="/friends/">Friends</a>', signed_in)
    # and it is reachable: the page it links to loads
    assert client.get(reverse("friends")).status_code == 200


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_the_events_page_has_no_second_study_groups_link_beside_its_title(client):
    content = client.get(reverse("events")).content.decode()
    title_row = content[content.index('<header class="cc-events-head">') :][:900]
    assert "/study/" not in title_row


def test_the_switch_is_for_phones_only():
    assert "display: none;" in block(
        block(SITE, "@media (min-width: 760px) {\n  .cc-switch"), ".cc-switch"
    )


@pytest.mark.django_db
@_PLAIN_STATIC_STORAGE
def test_the_study_groups_page_is_named_the_same_in_its_heading_and_title(client):
    content = client.get(reverse("study")).content.decode()
    assert "<title>Study groups — Campus Compass</title>" in content
    assert "<h1>Study groups</h1>" in content

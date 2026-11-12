"""Very long unbroken names must not widen the page (final edge-case audit, F6).

A room name or amenities line with no spaces cannot wrap by itself, so on a phone it pushed the
study rooms tab, "My study rooms" and the profile far past the screen (3,210px on a 390px screen).
Layout itself is checked in a real browser (see the PR); these tests keep the rules in place and make
sure every page that draws the booking list loads the stylesheet that has them.
"""

import re
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client

from resources.accounts import mark_email_confirmed

CSS = re.sub(
    r"/\*.*?\*/",
    "",
    (Path(settings.BASE_DIR) / "static" / "css" / "detail-pages.css").read_text(),
    flags=re.S,
)


def rule_for(selector: str) -> str:
    """The declarations of every rule whose selector list contains ``selector``, joined."""
    found = []
    for match in re.finditer(r"([^{}]+)\{([^{}]*)\}", CSS):
        if selector in [s.strip() for s in match.group(1).split(",")]:
            found.append(match.group(2))
    return " ".join(found)


@pytest.mark.parametrize(
    "selector",
    [
        ".cc-room-head",
        ".cc-room-head h3",
        ".cc-room-head p",
        ".cc-room-session-what",
        ".cc-booking-main",
        ".cc-booking-main p",
        ".cc-booking-when",
        ".cc-room-error",
    ],
)
def test_long_unbroken_text_wraps_in_the_rooms_and_booking_markup(selector):
    declarations = rule_for(selector)
    assert "overflow-wrap: anywhere" in declarations, selector


def test_the_demo_label_pill_can_wrap_inside_a_narrow_card():
    declarations = rule_for(".cc-room-head .cc-pill") + rule_for(".cc-booking-main .cc-pill")
    assert "white-space: normal" in declarations and "max-width: 100%" in declarations


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/profile/", "/profile/rooms/", "/buildings/1/?tab=rooms"])
def test_every_page_that_lists_study_rooms_loads_the_stylesheet_with_those_rules(path):
    from decimal import Decimal

    from resources.models import Building

    Building.objects.get_or_create(
        pk=1,
        defaults=dict(
            name="Layout Hall",
            campus_number="1",
            latitude=Decimal("35.3"),
            longitude=Decimal("-80.7"),
            building_type="academic",
        ),
    )
    user = get_user_model().objects.create_user("layoutuser", password="pw")
    mark_email_confirmed(user)
    client = Client()
    client.force_login(user)
    html = client.get(path).content.decode()
    assert "css/detail-pages.css" in html, path

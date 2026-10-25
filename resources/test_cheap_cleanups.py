"""Dead code and stale wording removed in chore/cheap-cleanups stays removed (docs/FEATURE_SWEEP.md,
fix-before-freeze item 10)."""

import re
from pathlib import Path

import pytest

from resources import access_schedule_data, clubs, event_views, service_hours_data

ROOT = Path(__file__).resolve().parent.parent

# Classes nothing in a template, script or view used any more. Each name is matched whole, so live
# neighbours such as cc-more or cc-notify-card are not affected. The old carousel's cc-carousel*,
# cc-feature-*, cc-round-button and cc-section-head are kept on purpose for the Featured carousel.
DEAD_CLASSES = [
    "cc-coming-soon",
    "cc-notify-head",
    "cc-notify-row",
    "cc-star-note",
    "cc-tip-body",
    "cc-title-row",
    "cc-form-error",
    "cc-popup-actions",
    "cc-popup-link",
    "cc-club-role",
    "cc-more-clubs",
    "cc-post-menu",
    "cc-interest",
    "cc-interest-name",
    "cc-interest--all",
]


@pytest.mark.parametrize("css_file", ["site.css", "account-pages.css", "map.css"])
def test_the_unused_classes_have_no_css_rules(css_file):
    css = (ROOT / "static" / "css" / css_file).read_text("utf-8")
    found = [c for c in DEAD_CLASSES if re.search(rf"\.{re.escape(c)}(?![\w-])", css)]
    assert found == []


def test_the_classes_that_look_unused_but_are_built_by_name_still_have_their_rules():
    # resource_detail.html writes cc-ico--{{ type_pill.tone }}, so food and rest are in use.
    css = (ROOT / "static" / "css" / "site.css").read_text("utf-8")
    assert ".cc-ico--food" in css and ".cc-ico--rest" in css
    assert ".cc-vote " in (ROOT / "static" / "css" / "map.css").read_text("utf-8")


def test_the_stylesheets_are_still_balanced():
    for name in ("site.css", "account-pages.css", "map.css"):
        css = (ROOT / "static" / "css" / name).read_text("utf-8")
        assert css.count("{") == css.count("}"), name
        assert css.count("/*") == css.count("*/"), name


def test_the_events_page_no_longer_builds_the_unused_post_clubs_list(client, django_user_model):
    user = django_user_model.objects.create_user("poster", password="CampusCompass9!")
    client.force_login(user)
    response = client.get("/events/")
    assert response.status_code == 200
    assert "postable_clubs" not in response.context
    assert not hasattr(event_views, "_clubs_user_can_post_for")


def test_unused_constants_are_gone():
    assert not hasattr(clubs, "ALREADY_REQUESTED")
    assert not hasattr(access_schedule_data, "CALENDAR_SOURCE_URL")
    assert not hasattr(service_hours_data, "FACILITY_ID_HOURS")
    assert "TODO" not in (ROOT / "resources" / "access_schedule_data.py").read_text("utf-8")


def test_no_code_comment_calls_the_resources_page_explore():
    """The page is Resources since Phase 20f. Board file names (Explore-Map-A.dc.html) and the nav
    icon's internal name stay; prose does not."""
    hits = []
    for folder in ("templates", "resources", "static"):
        for path in (ROOT / folder).rglob("*"):
            if path.suffix not in {".html", ".js", ".css", ".py"} or path.name.startswith("test_"):
                continue
            for number, line in enumerate(path.read_text("utf-8").splitlines(), 1):
                if re.search(r"\bExplore\b(?!-)", line):
                    hits.append(f"{path.relative_to(ROOT)}:{number}")
    assert hits == []

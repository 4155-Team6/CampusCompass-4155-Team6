"""Group A, Phases 11-12 (docs/pipeline/group-a/09-phase11-13-group-a-plan.md):
directions helper (Phase 1 of the plan), later extended with past events,
.ics export, Updates versus tips, and contacts.

In its own file for the same end-of-file-conflict reason as the other
test_phase*_group_a.py files.
"""

from decimal import Decimal

import pytest

from resources.directions import directions_url

# --- T1 directions_url -------------------------------------------------------


def test_directions_url_exact_urls():
    urls = directions_url(35.307100, -80.735200)
    assert urls.google == (
        "https://www.google.com/maps/dir/?api=1&destination=35.307100,-80.735200"
        "&travelmode=walking"
    )
    assert urls.apple == "https://maps.apple.com/?daddr=35.307100,-80.735200&dirflg=w"


def test_directions_url_accepts_decimal_float_and_str_equally():
    expected = directions_url(Decimal("35.3071"), -80.7352)
    assert directions_url(35.3071, -80.7352) == expected
    assert directions_url("35.3071", "-80.7352") == expected


def test_directions_url_never_uses_scientific_notation():
    urls = directions_url(1e-05, -0.00001)
    assert "destination=0.000010,-0.000010&" in urls.google
    assert "daddr=0.000010,-0.000010&" in urls.apple
    for lat, lng in [(1e-7, 1e-7), (Decimal("1E-8"), 0), (0, 0), (-0.0000001, 0)]:
        urls = directions_url(lat, lng)
        google_coordinates = urls.google.split("destination=")[1].split("&")[0]
        apple_coordinates = urls.apple.split("daddr=")[1].split("&")[0]
        assert "e" not in google_coordinates.lower()
        assert "e" not in apple_coordinates.lower()
        assert google_coordinates == apple_coordinates


@pytest.mark.parametrize(
    "lat, lng",
    [
        (91, 0),
        (-90.000001, 0),
        (0, 180.5),
        (float("nan"), 0),
        (0, float("inf")),
        (None, 0),
        (0, None),
        (True, 0),
        ("abc", 0),
    ],
)
def test_directions_url_rejects_bad_coordinates(lat, lng):
    with pytest.raises(ValueError):
        directions_url(lat, lng)


def test_directions_url_accepts_boundaries():
    assert directions_url(90, 180).google.endswith(
        "destination=90.000000,180.000000&travelmode=walking"
    )
    assert "destination=-90.000000,-180.000000" in directions_url(-90, -180).google


def test_directions_url_carries_no_key_or_user_identifier():
    for url in directions_url(35.3, -80.7):
        lowered = url.lower()
        assert "key=" not in lowered and "apikey" not in lowered and "user" not in lowered

"""Phase 8 task 3 (Group B): parking availability on the map and in its
parking panel.

Group A's occupancy simulation (resources/parking.py, test_phase8.py) is not
re-tested here; this file covers the display helper
(``parking_display.parking_availability``), the ``availability`` key it adds
to ``map_payload``'s parking entries, and that map.js shows it with a
"Simulated" label and "Availability not tracked" for untracked facilities.

In its own file (not appended to tests.py) so it merges without an
end-of-file conflict, like the other phase test files.
"""

from decimal import Decimal

import pytest
from django.urls import reverse

from resources.models import ParkingFacility
from resources.parking_display import NOT_TRACKED_TEXT, parking_availability
from resources.tests import _map_js_code, _map_payload_from


def _facility(name="Union Deck", total_spaces=400, occupied_spaces=100):
    return ParkingFacility.objects.create(
        name=name,
        facility_type=ParkingFacility.FacilityType.DECK,
        total_spaces=total_spaces,
        occupied_spaces=occupied_spaces,
        latitude=Decimal("35.309172"),
        longitude=Decimal("-80.735175"),
    )


# ---------------------------------------------------------------------------
# parking_availability
# ---------------------------------------------------------------------------


def test_tracked_facility_shows_free_of_total_and_is_simulated():
    a = parking_availability(400, 100)
    assert a["tracked"] is True
    assert a["simulated"] is True
    assert a["free"] == 300
    assert a["total"] == 400
    assert a["percent_full"] == 25
    assert a["text"] == "300 of 400 spaces free"


def test_null_total_spaces_is_not_tracked_and_has_no_number():
    a = parking_availability(None, 0)
    assert a == {"tracked": False, "text": NOT_TRACKED_TEXT}
    assert NOT_TRACKED_TEXT == "Availability not tracked"


def test_zero_total_spaces_is_treated_as_not_tracked():
    assert parking_availability(0, 0) == {"tracked": False, "text": NOT_TRACKED_TEXT}


@pytest.mark.parametrize(
    ("occupied", "level", "label"),
    [
        (0, "plenty", "Plenty of space"),
        (59, "plenty", "Plenty of space"),
        (60, "filling", "Filling up"),
        (89, "filling", "Filling up"),
        (90, "nearly_full", "Nearly full"),
        (99, "nearly_full", "Nearly full"),
        (100, "nearly_full", "Full"),
    ],
)
def test_levels_follow_percent_full(occupied, level, label):
    a = parking_availability(100, occupied)
    assert a["level"] == level
    assert a["level_label"] == label


def test_percent_full_rounds_down_so_100_means_no_space_free():
    a = parking_availability(400, 399)
    assert a["free"] == 1
    assert a["percent_full"] == 99
    assert a["level_label"] == "Nearly full"


def test_occupied_above_total_is_clamped_not_negative():
    a = parking_availability(50, 80)
    assert a["free"] == 0
    assert a["percent_full"] == 100
    assert a["level_label"] == "Full"
    assert a["text"] == "0 of 50 spaces free"


# ---------------------------------------------------------------------------
# map_payload
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_map_payload_parking_carries_availability_and_keeps_raw_fields(client):
    _facility("Union Deck", total_spaces=400, occupied_spaces=380)
    _facility("Mystery Lot", total_spaces=None, occupied_spaces=0)

    payload = _map_payload_from(client.get(reverse("map")))
    by_name = {row["name"]: row for row in payload["parking"]}

    deck = by_name["Union Deck"]
    assert deck["total_spaces"] == 400  # raw fields other tests rely on stay
    assert deck["occupied_spaces"] == 380
    assert deck["availability"] == parking_availability(400, 380)
    assert deck["availability"]["text"] == "20 of 400 spaces free"
    assert deck["availability"]["level"] == "nearly_full"

    lot = by_name["Mystery Lot"]
    assert lot["total_spaces"] is None
    assert lot["availability"] == {"tracked": False, "text": "Availability not tracked"}


@pytest.mark.django_db
def test_map_payload_availability_follows_the_simulation_step(client):
    """The map shows whatever Group A's command last wrote — no cached copy."""
    facility = _facility(total_spaces=100, occupied_spaces=10)
    first = _map_payload_from(client.get(reverse("map")))["parking"][0]["availability"]
    facility.occupied_spaces = 70
    facility.save(update_fields=["occupied_spaces"])
    second = _map_payload_from(client.get(reverse("map")))["parking"][0]["availability"]
    assert first["text"] == "90 of 100 spaces free"
    assert second["text"] == "30 of 100 spaces free"
    assert second["level"] == "filling"


# ---------------------------------------------------------------------------
# map.js
# ---------------------------------------------------------------------------


def test_map_js_labels_every_parking_level_simulated():
    code = _map_js_code()
    # The panel's and hover card's level sit beside a visible "Simulated" tag (the panel's also
    # above a "Simulated occupancy" note); the search row and the pin's name say "(simulated)".
    assert code.count('"cc-sim-tag" }, ["Simulated"]') == 2
    assert '"Simulated occupancy, not live parking data."' in code
    assert 'a.level_label + " (simulated)"' in code


def test_map_js_shows_not_tracked_instead_of_a_level():
    code = _map_js_code()
    assert "Availability not tracked" in code
    assert "availability not tracked" in code  # the pin's accessible name


def test_parking_pin_gauge_does_not_rely_on_colour_alone():
    code = _map_js_code()
    assert "PARKING_GAUGE_BARS = { plenty: 1, filling: 2, nearly_full: 3 }" in code
    assert "title: parkingPinTitle(p)" in code
    assert 'marker.ccPlace.kind === "parking" ? parkingPinTitle' in code  # pin name carries it


def test_map_js_never_shows_a_parking_count_or_percentage():
    """Only the level in words reaches the page: the payload's counts ("N of T spaces free",
    free, total, percent_full) are never read for display. percent_full only sizes the meter."""
    code = _map_js_code()
    for shown in ("a.text +", ".free", ".total", "% full", "spaces free", "total_spaces"):
        assert shown not in code, shown
    # a.text is "N of T spaces free": only the untracked branches may print it.
    for line in code.splitlines():
        if "a.text" in line:
            assert "!a.tracked" in line or "a.tracked ?" in line, line
    uses = [line for line in code.splitlines() if "percent_full" in line]
    assert len(uses) == 1 and "style.width" in uses[0]


def test_hover_card_and_panel_both_show_the_level_not_numbers():
    code = _map_js_code()
    hover = code[code.index("function showHover") : code.index("function hideHover")]
    assert "parkingLevelNode(place)" in hover
    assert "percent" not in hover and "free" not in hover
    panel = code[code.index("function openParkingPanel") : code.index("function refreshOpenPanel")]
    assert "parkingAvailabilityNodes(p)" in panel

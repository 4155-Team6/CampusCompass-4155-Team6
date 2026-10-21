"""Walking-directions links for a destination (Phase 12 task 2, Group A).

Pure helper, no request or database dependency. Both URLs omit the origin on
purpose so Google Maps and Apple Maps start from the user's current location.
No API key, routing service or user identifier is involved.
"""

import re
from decimal import Decimal, InvalidOperation
from typing import NamedTuple


class DirectionsUrls(NamedTuple):
    """Ready-made walking-directions URLs for one destination."""

    google: str
    apple: str


def _coordinate(value, *, limit: int, name: str) -> str:
    """Validate one coordinate and render it with 6 decimal places.

    Rendered with ``format(..., "f")`` on a ``Decimal`` so a tiny value is
    ``0.000010`` rather than scientific notation, which map apps reject.
    Raises ValueError for bool, None, NaN, infinity, non-numeric or
    out-of-range input.
    """
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{name} must be a number.")
    try:
        number = Decimal(str(value).strip())
    except InvalidOperation as error:
        raise ValueError(f"{name} must be a number.") from error
    if not number.is_finite():
        raise ValueError(f"{name} must be a finite number.")
    if not -limit <= number <= limit:
        raise ValueError(f"{name} must be between -{limit} and {limit}.")
    rendered = format(number.quantize(Decimal("0.000001")), "f")
    # A negative value that rounds to zero would render "-0.000000".
    return rendered[1:] if rendered.startswith("-") and Decimal(rendered) == 0 else rendered


def directions_url(lat, lng) -> DirectionsUrls:
    """Walking-directions URLs to a destination.

    Accepts ``Decimal``, ``float``, ``int`` or numeric ``str``. Raises
    ValueError for a non-finite, out-of-range or non-numeric coordinate.
    """
    lat_text = _coordinate(lat, limit=90, name="Latitude")
    lng_text = _coordinate(lng, limit=180, name="Longitude")
    return DirectionsUrls(
        google=(
            "https://www.google.com/maps/dir/?api=1"
            f"&destination={lat_text},{lng_text}&travelmode=walking"
        ),
        apple=f"https://maps.apple.com/?daddr={lat_text},{lng_text}&dirflg=w",
    )


def directions_for(place) -> dict | None:
    """``directions_url`` for any object with ``latitude`` and ``longitude`` (a
    Building, Resource or ParkingFacility), as the ``{"google", "apple"}`` dict
    the templates use. None when the place has no usable coordinates, which hides
    the Directions button.
    """
    try:
        return directions_url(place.latitude, place.longitude)._asdict()
    except ValueError:
        # Expected and handled: without valid destination coordinates there is
        # nothing to hand to a maps app, so the page simply shows no button.
        return None


_IOS_USER_AGENT = re.compile(r"iPhone|iPad|iPod")


def prefers_apple_maps(user_agent: str | None) -> bool:
    """True for an iOS browser, where Apple Maps should come first. Android and
    desktop get Google Maps first. Both links are always offered; this only
    orders them (Phase 12 acceptance: iOS opens Apple Maps, others Google Maps).
    """
    return bool(_IOS_USER_AGENT.search(user_agent or ""))

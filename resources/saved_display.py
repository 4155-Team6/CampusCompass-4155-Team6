"""Read-side helper for the Saved page's cards (Phase 19f A, Group B).

Group A's ``favorites.favorites_for`` decides what a student has saved, Group
A's ``access.access_now`` decides a building's door access, ``tips`` owns what
counts as an active tip and ``parking`` owns the simulated space counts. This
module never re-decides any of those: it only shapes them into one card per
saved place, the same split as ``parking_display.py`` and
``access_display.py``.

Owner rules kept here, and tested:
- tips are anonymous, so no tip author is ever read or returned;
- students never see the structured ``typical_open_time`` /
  ``typical_close_time`` fields or a Near Me score, so neither is output
  (``access_display`` already words the typical-hours fallback without times);
- parking figures are simulated and always carry a "Simulated" pill.
"""

from django.db.models import Q, prefetch_related_objects
from django.urls import reverse

from .access import access_now, access_snapshot
from .access_display import access_display
from .favorites import favorites_for
from .models import Favorite, Tip
from .parking_display import parking_availability
from .tips import latest_signals

# Pill tone per access level (Phase 13's levels, via access_display).
ACCESS_TONES = {"open": "rest", "id_required": "quiet", "restricted": "warn"}

# Pill tone and words per availability signal (Group A's Tip.AvailabilitySignal).
SIGNAL_PILLS = {
    Tip.AvailabilitySignal.EMPTY: ("Empty", "rest"),
    Tip.AvailabilitySignal.MODERATE: ("Moderate", "food"),
    Tip.AvailabilitySignal.FULL: ("Full", "warn"),
}

# Icon tile tone per Category.icon_key. These are every icon_key the seed
# writes (seed_demo_data.CATEGORIES and seed_demo_expansion_data): Rest
# "armchair", Food "tools-kitchen-2", Quiet Study "books", Parking Amenity
# "parking-amenity", Charging "plug", Entertainment "movie". Anything not
# listed is mute.
ICON_TONES = {
    "armchair": "rest",
    "tools-kitchen-2": "food",
    "books": "quiet",
}

# Parking pill tone per parking_display fullness level.
PARKING_TONES = {"plenty": "rest", "filling": "food", "nearly_full": "warn"}

SIMULATED_LABEL = "Simulated"
TIP_TEXT_LIMIT = 90

KIND_LABELS = {
    Favorite.TargetType.BUILDING: "Buildings",
    Favorite.TargetType.RESOURCE: "Resources",
    Favorite.TargetType.PARKING: "Parking",
}


def _shorten(text, limit=TIP_TEXT_LIMIT):
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def _coords(place):
    if place.latitude is None or place.longitude is None:
        return None, None
    return float(place.latitude), float(place.longitude)


def _tip_summary(tip):
    """The newest-tip line for a card: type, text and age. No author."""
    text = tip.text
    if not text and tip.availability_signal in SIGNAL_PILLS:
        text = SIGNAL_PILLS[tip.availability_signal][0]
    return {
        "type": tip.tip_type,
        "type_label": tip.get_tip_type_display(),
        "text": _shorten(text),
        "created_at": tip.created_at,
    }


def _access_pills(access):
    pills = [{"text": access["label"], "tone": ACCESS_TONES.get(access["level"], "mute")}]
    if access["changes_soon"]:
        pills.append({"text": "Changes soon", "tone": "food"})
    return pills


def saved_cards(user, *, at) -> dict:
    """One card per saved building, resource and parking facility.

    ``at`` is the aware instant every live figure is computed for (access,
    tip expiry, availability signals), so a test can freeze it.

    Returns ``{"cards": [...], "counts": {"all", "building", "resource",
    "parking"}}``. Cards come newest-saved first (``favorites_for``'s order,
    merged across the three kinds by the favourite's ``created_at``). Each
    card is a dict with ``kind``, ``obj``, ``url``, ``name``, ``subtitle``,
    ``icon_tone``, ``status`` (a list of ``{"text", "tone"}`` pills),
    ``newest_tip`` (``{"type", "type_label", "text", "created_at"}`` or
    None), ``lat``, ``lng`` and ``saved_at``.

    Query cost is fixed, not per place: favourites (2-4), saved times (1),
    resource buildings and categories (2), the access snapshot (2), signals
    (1) and newest tips (1).
    """
    favorites = favorites_for(user)
    buildings = favorites[Favorite.TargetType.BUILDING]
    resources = favorites[Favorite.TargetType.RESOURCE]
    parking = favorites[Favorite.TargetType.PARKING]
    prefetch_related_objects(resources, "building", "categories")

    saved_at = {
        (target_type, target_id): created_at
        for target_type, target_id, created_at in Favorite.objects.filter(user=user).values_list(
            "target_type", "target_id", "created_at"
        )
    }

    # Door access, once per building, from one snapshot.
    access_buildings = {b.pk: b for b in buildings}
    for resource in resources:
        if resource.building_id:
            access_buildings.setdefault(resource.building_id, resource.building)
    access = {}
    if access_buildings:
        snapshot = access_snapshot(at, list(access_buildings))
        for pk, building in access_buildings.items():
            access[pk] = access_display(
                access_now(building, at, snapshot=snapshot),
                at=at,
                schedule_status=building.access_schedule_status,
            )

    signals = latest_signals([r.pk for r in resources], now=at) if resources else {}

    newest_by_resource, newest_by_building = {}, {}
    if buildings or resources:
        tips = (
            Tip.objects.active(now=at)
            .filter(
                Q(resource_id__in=[r.pk for r in resources])
                | Q(building_id__in=[b.pk for b in buildings])
            )
            .order_by("-created_at", "-id")
        )
        for tip in tips:
            if tip.resource_id:
                newest_by_resource.setdefault(tip.resource_id, tip)
            if tip.building_id:
                newest_by_building.setdefault(tip.building_id, tip)

    cards = []
    for building in buildings:
        tip = newest_by_building.get(building.pk)
        lat, lng = _coords(building)
        cards.append(
            {
                "kind": Favorite.TargetType.BUILDING,
                "obj": building,
                "url": reverse("building_detail", args=[building.pk]),
                "name": building.name,
                "subtitle": f"Building {building.campus_number}",
                "icon_tone": "acc",
                "status": _access_pills(access[building.pk]),
                "newest_tip": _tip_summary(tip) if tip else None,
                "lat": lat,
                "lng": lng,
                "saved_at": saved_at.get((Favorite.TargetType.BUILDING, building.pk)),
            }
        )

    for resource in resources:
        if resource.building_id:
            building = resource.building
            if resource.floor:
                subtitle = f"{building.name}, floor {resource.floor}"
            else:
                subtitle = building.name
            status = _access_pills(access[resource.building_id])
        else:
            subtitle = "Outdoors"
            status = []
        signal = signals.get(resource.pk)
        if signal and signal[0] in SIGNAL_PILLS:
            text, tone = SIGNAL_PILLS[signal[0]]
            status.append({"text": text, "tone": tone})
        categories = list(resource.categories.all())
        icon_tone = ICON_TONES.get(categories[0].icon_key, "mute") if categories else "mute"
        tip = newest_by_resource.get(resource.pk)
        lat, lng = _coords(resource)
        cards.append(
            {
                "kind": Favorite.TargetType.RESOURCE,
                "obj": resource,
                "url": reverse("resource_detail", args=[resource.pk]),
                "name": resource.name,
                "subtitle": subtitle,
                "icon_tone": icon_tone,
                "status": status,
                "newest_tip": _tip_summary(tip) if tip else None,
                "lat": lat,
                "lng": lng,
                "saved_at": saved_at.get((Favorite.TargetType.RESOURCE, resource.pk)),
            }
        )

    for facility in parking:
        availability = parking_availability(facility.total_spaces, facility.occupied_spaces)
        if availability["tracked"]:
            status = [
                {
                    "text": availability["text"],
                    "tone": PARKING_TONES.get(availability["level"], "mute"),
                },
                {"text": SIMULATED_LABEL, "tone": "mute"},
            ]
        else:
            status = [{"text": availability["text"], "tone": "mute"}]
        lat, lng = _coords(facility)
        cards.append(
            {
                "kind": Favorite.TargetType.PARKING,
                "obj": facility,
                # Parking has no page of its own; Explore is where it lives.
                "url": reverse("map"),
                "name": facility.name,
                "subtitle": f"Parking · {facility.get_facility_type_display()}",
                "icon_tone": "mute",
                "status": status,
                "newest_tip": None,
                "lat": lat,
                "lng": lng,
                "saved_at": saved_at.get((Favorite.TargetType.PARKING, facility.pk)),
            }
        )

    cards.sort(key=lambda card: (card["saved_at"] is not None, card["saved_at"]), reverse=True)
    counts = {
        "all": len(cards),
        "building": len(buildings),
        "resource": len(resources),
        "parking": len(parking),
    }
    return {"cards": cards, "counts": counts}

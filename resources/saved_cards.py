"""The cards on the Saved page (Phase 19f): each saved building or resource with a live status
pill and its newest active tip, built from favorites_for's result in a fixed number of queries
however many places are saved (the snapshot of door access, one tips query, one categories prefetch).

Read-only. Door access is shown as a level only (never open or close times); a place with no
access data says so. Parking is not on this page (plan Q12 hold, see saved_view).
"""

from django.db.models import Prefetch
from django.utils import timezone

from .access import access_now, access_snapshot
from .models import BuildingAccessWindow, Category, Resource, Tip

TYPES = ("buildings", "resources")
SORTS = ("recent", "name")
DEFAULT_SORT = "recent"
TIP_SNIPPET_CHARS = 110

# Pill wording and tone. Tones are the shared token families (rest, food, quiet, warn, mute).
ACCESS_PILLS = {
    BuildingAccessWindow.AccessLevel.OPEN: ("Open to all", "rest"),
    BuildingAccessWindow.AccessLevel.ID_REQUIRED: ("49er ID required", "food"),
    BuildingAccessWindow.AccessLevel.RESTRICTED: ("Restricted", "warn"),
}
UNKNOWN_ACCESS_PILL = ("Access unknown", "mute")
TIP_TONES = {
    "issue": "warn",
    "heads_up": "food",
    "accessibility": "quiet",
    "availability": "rest",
    "recommendation": "accent",
}
SIGNAL_TONES = {"empty": "rest", "moderate": "food", "full": "warn"}

# Category icon_key -> the icon name _place_icon.html draws.
ICON_BY_KEY = {
    "armchair": "armchair",
    "tools-kitchen-2": "food",
    "books": "books",
    "plug": "plug",
    "parking-amenity": "parking",
    "parking-facility": "parking",
}
TONE_BY_ICON = {"armchair": "rest", "food": "food", "books": "quiet", "plug": "quiet"}


def clean_type(value):
    """``?type=`` as one of TYPES, or "" (everything) for anything else."""
    return value if value in TYPES else ""


def clean_sort(value):
    """``?sort=`` as one of SORTS; an unknown value is the default, never an error."""
    return value if value in SORTS else DEFAULT_SORT


def _signal_label(tip):
    """ "Moderate" from "Moderate — some space"."""
    return tip.get_availability_signal_display().split(" — ")[0]


def _access_pill(building, snapshot, now):
    level = access_now(building, now, snapshot=snapshot).level
    label, tone = ACCESS_PILLS.get(level, UNKNOWN_ACCESS_PILL)
    return {"label": label, "tone": tone}


def _snippet(text):
    text = " ".join((text or "").split())
    if len(text) <= TIP_SNIPPET_CHARS:
        return text
    return text[: TIP_SNIPPET_CHARS - 1].rstrip() + "…"


def build_cards(favorites, *, now=None):
    """Cards for ``favorites`` (``favorites_for``'s result), newest-saved first within each kind
    and buildings before resources. Each card is a dict: kind, obj, name, subtitle, icon, tone,
    pill ({"label", "tone"} or None), tip ({"type", "label", "text", "created_at"} or None).
    """
    now = now or timezone.now()
    buildings = list(favorites.get("building", []))
    resources = list(favorites.get("resource", []))
    if not buildings and not resources:
        return []

    # Resources again, with what the cards need, in one query each (not one per card).
    resource_ids = [r.pk for r in resources]
    resources_by_id = {
        r.pk: r
        for r in Resource.objects.filter(pk__in=resource_ids)
        .select_related("building")
        .prefetch_related(Prefetch("categories", queryset=Category.objects.order_by("name")))
    }
    resources = [resources_by_id[r.pk] for r in resources if r.pk in resources_by_id]

    # Door access for every building a card needs: the saved ones and those holding saved resources.
    building_ids = {b.pk for b in buildings} | {r.building_id for r in resources if r.building_id}
    snapshot = access_snapshot(now, building_ids)

    # Newest active tip per place, one query for all of them.
    newest_tip, newest_signal = {}, {}
    rows = Tip.objects.active(now=now).filter(
        building_id__in=[b.pk for b in buildings]
    ) | Tip.objects.active(now=now).filter(resource_id__in=resource_ids)
    for tip in rows.order_by("-created_at", "-id"):
        for key in (("building", tip.building_id), ("resource", tip.resource_id)):
            if key[1] is None:
                continue
            newest_tip.setdefault(key, tip)
            if tip.tip_type == Tip.TipType.AVAILABILITY:
                newest_signal.setdefault(key, tip)

    cards = []
    for building in buildings:
        tip = newest_tip.get(("building", building.pk))
        cards.append(
            {
                "kind": "building",
                "obj": building,
                "name": building.name,
                "subtitle": (
                    f"Building {building.campus_number}" if building.campus_number else "Building"
                ),
                "icon": "building",
                "tone": "accent",
                "pill": _access_pill(building, snapshot, now),
                "tip": _tip_card(tip),
            }
        )
    for resource in resources:
        category = next(iter(resource.categories.all()), None)
        icon = ICON_BY_KEY.get(category.icon_key if category else "", "default")
        signal = newest_signal.get(("resource", resource.pk))
        if signal is not None:
            pill = {
                "label": _signal_label(signal),
                "tone": SIGNAL_TONES.get(signal.availability_signal, "mute"),
            }
        elif resource.building_id:
            pill = _access_pill(resource.building, snapshot, now)
        else:
            pill = None
        place = resource.building.name if resource.building_id else "Outdoors"
        floor = f"floor {resource.floor}" if resource.floor else ""
        cards.append(
            {
                "kind": "resource",
                "obj": resource,
                "name": resource.name,
                "subtitle": " · ".join(part for part in (place, floor) if part),
                "icon": icon,
                "tone": TONE_BY_ICON.get(icon, "mute"),
                "pill": pill,
                "tip": _tip_card(newest_tip.get(("resource", resource.pk))),
            }
        )
    return cards


def _tip_card(tip):
    if tip is None:
        return None
    return {
        "type": tip.tip_type,
        "tone": TIP_TONES.get(tip.tip_type, "mute"),
        "label": tip.get_tip_type_display(),
        "text": _snippet(tip.text) or (_signal_label(tip) if tip.availability_signal else ""),
        "created_at": tip.created_at,
    }


def filter_and_sort(cards, *, type_filter, sort):
    """``cards`` narrowed to buildings or resources and ordered: "recent" keeps the saved order
    (as given), "name" is A to Z."""
    if type_filter == "buildings":
        cards = [c for c in cards if c["kind"] == "building"]
    elif type_filter == "resources":
        cards = [c for c in cards if c["kind"] == "resource"]
    if sort == "name":
        cards = sorted(cards, key=lambda c: c["name"].lower())
    return cards

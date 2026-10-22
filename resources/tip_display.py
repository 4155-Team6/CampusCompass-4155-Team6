"""Read-side helpers for showing tips (Phase 10 tasks 7-8, Group B).

Group A's ``resources/tips.py`` owns every write (``create_tip``,
``cast_vote``) and the "what counts as active" rule
(``Tip.objects.active()``). This module only shapes active tips for
display: the per-tip vote counts the detail pages show next to the
Confirm/Resolved buttons, and the per-pin count and most-severe type the
map draws.

A tip is counted where it is attached: a tip on a building counts on that
building's pin, a tip on a resource counts on that resource's pin, and a
tip on both counts on both. A tip attached only to a resource inside a
building does not count on the building's pin.
"""

from django.db.models import Count, Q

from .models import Tip, TipVote

# Most severe first: issue over heads_up over the rest (master plan Phase
# 10 task 8). The order among "the rest" isn't specified by the plan, so it
# just follows the order a student is most likely to act on.
TIP_SEVERITY = [
    Tip.TipType.ISSUE,
    Tip.TipType.HEADS_UP,
    Tip.TipType.ACCESSIBILITY,
    Tip.TipType.AVAILABILITY,
    Tip.TipType.RECOMMENDATION,
]
_SEVERITY_RANK = {tip_type: rank for rank, tip_type in enumerate(TIP_SEVERITY)}

# How many tips a detail page lists, unchanged from Phase 5B's page.
TIPS_SHOWN = 10


def most_severe(tip_types):
    """The most severe of ``tip_types`` (any iterable), or ``None`` if empty."""
    return min(tip_types, key=lambda t: _SEVERITY_RANK.get(t, len(TIP_SEVERITY)), default=None)


def tip_summaries(*, now=None):
    """``(by_building, by_resource)``, each ``{id: {"count": n, "top_type": t}}``
    for every building/resource with at least one active tip. One query for
    the whole map, however many pins it has.
    """
    by_building, by_resource = {}, {}
    rows = Tip.objects.active(now=now).values_list("building_id", "resource_id", "tip_type")
    for building_id, resource_id, tip_type in rows:
        for summaries, key in ((by_building, building_id), (by_resource, resource_id)):
            if key is None:
                continue
            entry = summaries.setdefault(key, {"count": 0, "top_type": tip_type})
            entry["count"] += 1
            entry["top_type"] = most_severe([entry["top_type"], tip_type])
    return by_building, by_resource


# How many tips the map panel lists per place (the rest are one tap away on the detail page).
MAP_TIPS_SHOWN = 3


def tips_by_place(*, now=None, limit=MAP_TIPS_SHOWN):
    """``(by_building, by_resource)``, each ``{id: [tip, ...]}``: up to ``limit`` newest
    active tips per building/resource for the map panel (Phase 19e), each
    ``{"id", "type", "label", "text", "created_at", "confirm_count"}``. One query for the
    whole map, however many pins it has. Attached the same way ``tip_summaries``
    counts them. A tip with no text (an availability signal alone) shows its signal.
    """
    by_building, by_resource = {}, {}
    rows = (
        Tip.objects.active(now=now)
        .annotate(confirm_count=Count("votes", filter=Q(votes__kind=TipVote.Kind.CONFIRM)))
        .order_by("-created_at")
    )
    for tip in rows:
        entry = {
            "id": tip.id,
            "type": tip.tip_type,
            "label": tip.get_tip_type_display(),
            "text": tip.text or (tip.get_availability_signal_display() or ""),
            "created_at": tip.created_at.isoformat(),
            "confirm_count": tip.confirm_count,
        }
        for tips_by_id, key in ((by_building, tip.building_id), (by_resource, tip.resource_id)):
            if key is None:
                continue
            placed = tips_by_id.setdefault(key, [])
            if len(placed) < limit:
                placed.append(entry)
    return by_building, by_resource


def tips_for_page(tips, *, tip_type=None):
    """The ``TIPS_SHOWN`` newest active tips from ``tips`` (a ``Tip``
    queryset already narrowed to one building or resource), each with
    ``confirm_count`` and ``resolved_count``, for ``_tip_list.html``.
    ``tip_type`` narrows to one type; an unknown value is ignored rather
    than showing nothing.
    """
    tips = tips.active()
    if tip_type in Tip.TipType.values:
        tips = tips.filter(tip_type=tip_type)
    return list(
        tips.annotate(
            confirm_count=Count("votes", filter=Q(votes__kind=TipVote.Kind.CONFIRM)),
            resolved_count=Count("votes", filter=Q(votes__kind=TipVote.Kind.RESOLVED)),
        ).order_by("-created_at")[:TIPS_SHOWN]
    )

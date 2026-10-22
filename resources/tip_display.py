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

from django.db.models import Count, OuterRef, Q, Subquery
from django.utils import timezone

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


def crowd_by_place(*, now=None):
    """``(by_building, by_resource)``, each ``{id: {"crowd", "crowd_age_min"}}`` (Phase 20d): how
    crowded a place is right now, from its newest active, unexpired availability tip. ``crowd`` is
    "empty", "moderate" or "full"; ``crowd_age_min`` is how many whole minutes ago it was
    reported. One query for the whole map, newest first, keeping the first tip seen per place.

    A resource uses tips about that resource. A building uses only tips about the building itself
    (no resource named): its own newest tip, never an average of the places inside, and a tip
    about one room does not mark the whole building. A place with no live tip is absent here.
    Resolved and expired tips are left out by ``Tip.objects.active``.
    """
    now = now or timezone.now()
    by_building, by_resource = {}, {}
    rows = (
        Tip.objects.active(now=now)
        .filter(tip_type=Tip.TipType.AVAILABILITY)
        .order_by("-created_at", "-id")
        .values_list("building_id", "resource_id", "availability_signal", "created_at")
    )
    for building_id, resource_id, signal, created_at in rows:
        if resource_id is not None:
            target, key = by_resource, resource_id
        elif building_id is not None:
            target, key = by_building, building_id
        else:
            continue
        if key not in target:
            minutes = max(0, int((now - created_at).total_seconds() // 60))
            target[key] = {"crowd": signal, "crowd_age_min": minutes}
    return by_building, by_resource


# How many tips the map panel lists per place (the rest are one tap away on the detail page).
MAP_TIPS_SHOWN = 3


def tips_by_place(*, now=None, limit=MAP_TIPS_SHOWN, viewer=None):
    """``(by_building, by_resource)``, each ``{id: [tip, ...]}``: up to ``limit`` newest
    active tips per building/resource for the map panel (Phase 19e), each
    ``{"id", "type", "label", "text", "created_at", "expires_at", "confirm_count",
    "resolved_count", "my_vote"}``. One query for the whole map, however many pins it has (plus one for the
    ``viewer``'s own votes). Attached the same way ``tip_summaries`` counts them. A tip with no
    text (an availability signal alone) shows its signal. ``my_vote`` is the signed-in viewer's
    own vote on that tip ("confirm" or "resolved"), else None; it is what lets the map panel mark
    your choice (Phase 20c). The tip ``id`` is what its vote buttons post to.
    """
    by_building, by_resource = {}, {}
    rows = (
        Tip.objects.active(now=now)
        .annotate(
            confirm_count=Count("votes", filter=Q(votes__kind=TipVote.Kind.CONFIRM)),
            resolved_count=Count("votes", filter=Q(votes__kind=TipVote.Kind.RESOLVED)),
        )
        .order_by("-created_at")
    )
    my_votes = {}
    if viewer is not None and getattr(viewer, "is_authenticated", False):
        my_votes = dict(
            TipVote.objects.filter(
                user=viewer, kind__in=(TipVote.Kind.CONFIRM, TipVote.Kind.RESOLVED)
            ).values_list("tip_id", "kind")
        )
    for tip in rows:
        entry = {
            "id": tip.id,
            "type": tip.tip_type,
            "label": tip.get_tip_type_display(),
            "text": tip.text or (tip.get_availability_signal_display() or ""),
            "created_at": tip.created_at.isoformat(),
            "expires_at": tip.expires_at.isoformat() if tip.expires_at else None,
            "confirm_count": tip.confirm_count,
            "resolved_count": tip.resolved_count,
            "my_vote": my_votes.get(tip.id),
        }
        for tips_by_id, key in ((by_building, tip.building_id), (by_resource, tip.resource_id)):
            if key is None:
                continue
            placed = tips_by_id.setdefault(key, [])
            if len(placed) < limit:
                placed.append(entry)
    return by_building, by_resource


def tips_for_page(tips, *, tip_type=None, viewer=None):
    """The ``TIPS_SHOWN`` newest active tips from ``tips`` (a ``Tip``
    queryset already narrowed to one building or resource), each with
    ``confirm_count`` and ``resolved_count``, for ``_tip_list.html``.
    ``tip_type`` narrows to one type; an unknown value is ignored rather
    than showing nothing. For a signed-in ``viewer`` each tip also has ``my_vote``
    ("confirm", "resolved" or None), in the same query, so the page can mark their own vote.
    """
    tips = tips.active()
    if tip_type in Tip.TipType.values:
        tips = tips.filter(tip_type=tip_type)
    tips = tips.annotate(
        confirm_count=Count("votes", filter=Q(votes__kind=TipVote.Kind.CONFIRM)),
        resolved_count=Count("votes", filter=Q(votes__kind=TipVote.Kind.RESOLVED)),
    )
    if viewer is not None and getattr(viewer, "is_authenticated", False):
        own = TipVote.objects.filter(
            tip=OuterRef("pk"),
            user=viewer,
            kind__in=(TipVote.Kind.CONFIRM, TipVote.Kind.RESOLVED),
        ).values("kind")[:1]
        tips = tips.annotate(my_vote=Subquery(own))
    return list(tips.order_by("-created_at")[:TIPS_SHOWN])


# Pill tone per tip type (the shared token families), for pages that draw a tip's type.
TIP_TONES = {
    "issue": "warn",
    "heads_up": "food",
    "accessibility": "quiet",
    "availability": "rest",
    "recommendation": "accent",
}

# How many tips the Updates page's Tips filter lists.
SAVED_TIPS_SHOWN = 20


def tips_on_saved_places(user, *, limit=SAVED_TIPS_SHOWN, now=None):
    """``(total, tips)`` for the active tips on the buildings and resources ``user`` saved, newest
    first: ``total`` counts all of them, ``tips`` is the newest ``limit``, each ``{"id", "type",
    "label", "text", "place", "place_url_kind", "place_id", "created_at"}``. Read-only, at most
    three queries (saved ids, the count, the tips) however many places or tips there are.
    Anonymous users have none. Authors are never exposed (tips are anonymous everywhere).
    """
    from django.db.models import Q

    from .favorites import favorite_ids

    if not getattr(user, "is_authenticated", False):
        return 0, []
    saved = favorite_ids(user)
    building_ids = saved.get("building", set())
    resource_ids = saved.get("resource", set())
    if not building_ids and not resource_ids:
        return 0, []
    tips = Tip.objects.active(now=now).filter(
        Q(building_id__in=building_ids) | Q(resource_id__in=resource_ids)
    )
    total = tips.count()
    rows = tips.select_related("building", "resource").order_by("-created_at", "-id")[:limit]
    result = []
    for tip in rows:
        if tip.resource_id:
            kind, place_id, place = "resource", tip.resource_id, tip.resource.name
        else:
            kind, place_id, place = "building", tip.building_id, tip.building.name
        result.append(
            {
                "id": tip.id,
                "type": tip.tip_type,
                "label": tip.get_tip_type_display(),
                "tone": TIP_TONES.get(tip.tip_type, "mute"),
                "text": tip.text or (tip.get_availability_signal_display() or ""),
                "place": place,
                "place_url_kind": kind,
                "place_id": place_id,
                "created_at": tip.created_at,
            }
        )
    return total, result

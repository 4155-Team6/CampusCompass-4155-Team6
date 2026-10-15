"""Toggle and read back a student's favourites.

Phase 5 Task 4 (A-3 in docs/pipeline/group-b/07-pwa-and-phase6-plan.md
§4.2): one table serves all three target kinds (``Favorite.target_type`` +
``target_id``, same pattern as ``Report``), so these functions are the only
way the rest of the app should touch ``Favorite``. Parking favouriting
works here at the function level (A-3's own accept criterion) even though
no view exposes it yet — Group B's UI stays on hold for parking specifically
(plan Q12), a UI decision, not a backend one.

``most_favorited`` (Phase 8 Task 4, Group A) is the odd one out: it's not
per-user, it's the admin analytics aggregate across everyone.
"""

from django.core.exceptions import ValidationError
from django.db.models import Count

from resources.models import Building, Favorite, ParkingFacility, Resource

_TARGET_MODELS = {
    Favorite.TargetType.BUILDING: Building,
    Favorite.TargetType.RESOURCE: Resource,
    Favorite.TargetType.PARKING: ParkingFacility,
}

UNKNOWN_TARGET_TYPE = "Not a valid favourite target."
TARGET_DOES_NOT_EXIST = "That doesn't exist."


def toggle_favorite(user, target_type, target_id) -> bool:
    """Create or remove the ``(user, target_type, target_id)`` favourite.

    Returns ``True`` if the target is now favourited, ``False`` if a
    favourite was just removed. Raises ``ValidationError`` for an unknown
    ``target_type`` or a ``target_id`` that doesn't exist — toggling a
    favourite for something gone is never silently allowed to create an
    orphaned row.
    """
    model = _TARGET_MODELS.get(target_type)
    if model is None:
        raise ValidationError({"target_type": UNKNOWN_TARGET_TYPE})
    if not model.objects.filter(pk=target_id).exists():
        raise ValidationError({"target_id": TARGET_DOES_NOT_EXIST})

    existing = Favorite.objects.filter(
        user=user, target_type=target_type, target_id=target_id
    ).first()
    if existing:
        existing.delete()
        return False
    Favorite.objects.create(user=user, target_type=target_type, target_id=target_id)
    return True


def favorite_ids(user) -> dict:
    """``{target_type: {target_id, ...}}`` for every favourite the user
    has, across all three target kinds (an empty set for any kind with
    none) — the shape a template needs to answer "is this one starred?"
    without a query per item.
    """
    result = {target_type: set() for target_type in _TARGET_MODELS}
    for target_type, target_id in Favorite.objects.filter(user=user).values_list(
        "target_type", "target_id"
    ):
        result.setdefault(target_type, set()).add(target_id)
    return result


def favorites_for(user) -> dict:
    """``{target_type: [target, ...]}``, newest-favourited-first, resolved
    to the actual ``Building``/``Resource``/``ParkingFacility`` objects. A
    favourite whose target has since been deleted is left out rather than
    erroring — the ``Favorite`` row itself is untouched (no cleanup here),
    it just never surfaces until/unless something clears it.
    """
    result = {target_type: [] for target_type in _TARGET_MODELS}
    ids_by_type = {}
    for target_type, target_id in (
        Favorite.objects.filter(user=user)
        .order_by("-created_at")
        .values_list("target_type", "target_id")
    ):
        ids_by_type.setdefault(target_type, []).append(target_id)

    for target_type, ids in ids_by_type.items():
        model = _TARGET_MODELS.get(target_type)
        if model is None:
            continue
        objects_by_id = {obj.pk: obj for obj in model.objects.filter(pk__in=ids)}
        result[target_type] = [objects_by_id[i] for i in ids if i in objects_by_id]
    return result


def most_favorited(target_type, limit=10) -> list:
    """The ``limit`` most-favourited objects of one target type, each
    paired with its favourite count, most-favourited first (ties broken by
    target_id for a stable order). Counts every user's favourites, not one
    user's — this is the admin analytics view's data, not a student-facing
    list. Resolves every favourited id rather than just the top `limit` so
    a deleted target (same stale-favourite case ``favorites_for`` handles)
    never shrinks the result below `limit` when enough real ones exist.
    """
    model = _TARGET_MODELS.get(target_type)
    if model is None:
        return []
    counts = list(
        Favorite.objects.filter(target_type=target_type)
        .values("target_id")
        .annotate(count=Count("id"))
        .order_by("-count", "target_id")
    )
    objects_by_id = {
        obj.pk: obj for obj in model.objects.filter(pk__in=[c["target_id"] for c in counts])
    }
    result = []
    for row in counts:
        obj = objects_by_id.get(row["target_id"])
        if obj is None:
            continue
        result.append((obj, row["count"]))
        if len(result) == limit:
            break
    return result

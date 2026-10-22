"""The Report page's place picker (Phase 19f): step 1 is a search over buildings, resources and
parking lots, step 2 the details form. Search is a plain GET (``?q=`` and ``?kind=``), so it works
without JavaScript, and each result links to ``?target_type=&target_id=``, the same deep link the
detail pages and the map already use. Read-only: nothing here writes.

Recent places are the ones this user reported before, newest first (there is no other history of
what a student looked at). Results are capped, with a fixed number of queries.
"""

from .models import Building, ParkingFacility, Report, Resource

KINDS = ("buildings", "places", "parking")
RESULTS_PER_GROUP = 8
RECENT_SHOWN = 5

_MODELS = {"building": Building, "resource": Resource, "parking": ParkingFacility}
_LABELS = {"building": "Building", "resource": "Place", "parking": "Parking"}


def clean_kind(value):
    """``?kind=`` as one of KINDS, or "" (all) for anything else."""
    return value if value in KINDS else ""


def _row(kind, obj):
    if kind == "building":
        sub = f"Building {obj.campus_number}" if obj.campus_number else "Building"
    elif kind == "resource":
        sub = " · ".join(
            part
            for part in (
                obj.building.name if obj.building_id else "Outdoors",
                f"floor {obj.floor}" if obj.floor else "",
            )
            if part
        )
    else:
        sub = "Parking"
    return {
        "kind": kind,
        "kind_label": _LABELS[kind],
        "pk": obj.pk,
        "name": obj.name,
        "sub": sub,
        "value": f"{kind}:{obj.pk}",
    }


def _recent_pairs(user):
    """``[(kind, pk), ...]`` this user reported before, newest first, no repeats."""
    if not getattr(user, "is_authenticated", False):
        return []
    seen, pairs = set(), []
    rows = Report.objects.filter(user=user, target_type__in=list(_MODELS)).order_by(
        "-created_at", "-id"
    )
    for kind, pk in rows.values_list("target_type", "target_id")[:60]:
        if (kind, pk) not in seen:
            seen.add((kind, pk))
            pairs.append((kind, pk))
    return pairs


def _lookup(pairs):
    """Rows for ``pairs`` in the given order; places that no longer exist are left out."""
    found = {}
    for kind, model in _MODELS.items():
        pks = [pk for k, pk in pairs if k == kind]
        if not pks:
            continue
        queryset = model.objects.filter(pk__in=pks)
        if kind == "resource":
            queryset = queryset.select_related("building")
        found.update({(kind, obj.pk): _row(kind, obj) for obj in queryset})
    return [found[pair] for pair in pairs if pair in found]


def chosen_place(raw):
    """The picked place as a row, from a ``kind:pk`` value (or None when it is empty, malformed
    or no longer exists)."""
    kind, _, pk = (raw or "").partition(":")
    if kind not in _MODELS or not pk.isdigit():
        return None
    rows = _lookup([(kind, int(pk))])
    return rows[0] if rows else None


def picker_context(user, query, kind):
    """What step 1 shows: ``recent`` (rows), ``groups`` ([{"title", "rows"}]) for a search, and
    ``searched`` (True when there is a query). With no query: the recent places only."""
    query = (query or "").strip()[:80]
    recent = _lookup(_recent_pairs(user)[:RECENT_SHOWN])
    context = {
        "query": query,
        "kind": kind,
        "recent": recent,
        "groups": [],
        "searched": bool(query),
    }
    if not query:
        return context
    recent_order = {row["value"]: index for index, row in enumerate(_lookup(_recent_pairs(user)))}

    def ranked(rows):
        # places this user reported before come first, then A to Z
        return sorted(
            rows, key=lambda r: (recent_order.get(r["value"], len(recent_order)), r["name"].lower())
        )[:RESULTS_PER_GROUP]

    if kind in ("", "buildings"):
        rows = [_row("building", b) for b in Building.objects.filter(name__icontains=query)]
        context["groups"].append({"title": "Buildings", "rows": ranked(rows)})
    if kind in ("", "places", "parking"):
        rows = []
        if kind != "parking":
            rows += [
                _row("resource", r)
                for r in Resource.objects.filter(name__icontains=query).select_related("building")
            ]
        if kind in ("", "parking"):
            rows += [
                _row("parking", p) for p in ParkingFacility.objects.filter(name__icontains=query)
            ]
        context["groups"].append({"title": "Places", "rows": ranked(rows)})
    return context

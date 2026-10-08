"""Create tips and read back recent availability signals.

Phase 5 Tasks 2-3 (A-1, A-2 in docs/pipeline/group-b/07-pwa-and-phase6-plan.md
§4.2): ``create_tip`` is the only way a ``Tip`` row should be created from a
view — ``Tip.save()`` already enforces the shared submission cap the same
way ``register_club`` relies on ``Club.save()`` to. ``latest_signals`` is the
bulk read both ``ranking.py`` and (eventually) ``map_payload()`` need, so
scoring or listing N resources costs one query, not N.
"""

from datetime import timedelta

from django.core.exceptions import ValidationError
from django.utils import timezone

from resources.models import Tip

# A tip older than this scores neutral in ranking and isn't shown as
# "current" anywhere — proposal value (07-pwa-and-phase6-plan.md A-1): no
# single tip stays authoritative forever.
RECENT_WINDOW = timedelta(hours=2)

_VALID_SIGNALS = {choice for choice, _label in Tip.AvailabilitySignal.choices}


def create_tip(*, user, resource, availability_signal, text="") -> Tip:
    """Record one availability tip for ``resource``.

    Raises ``SubmissionLimitExceeded`` at the shared 25-per-7-days cap
    (``Tip.save`` enforces it, the same way ``Report``/``Club`` do) and
    ``ValidationError`` for a signal outside ``Tip.AvailabilitySignal``.
    """
    if availability_signal not in _VALID_SIGNALS:
        raise ValidationError({"availability_signal": "Not a valid availability signal."})
    return Tip.objects.create(
        user=user,
        resource=resource,
        availability_signal=availability_signal,
        text=text.strip(),
    )


def latest_signals(resource_ids, *, since=None) -> dict:
    """``{resource_id: (signal, created_at)}`` for whichever of
    ``resource_ids`` have a tip newer than ``since`` (default:
    ``RECENT_WINDOW`` ago). Always exactly one query, regardless of how
    many ids are passed: ordering by ``(resource_id, -created_at)`` groups
    each resource's tips together with its newest first, so keeping only
    the first row seen per ``resource_id`` while iterating is enough —
    no per-resource query, no window function needed.
    """
    since = since or (timezone.now() - RECENT_WINDOW)
    rows = (
        Tip.objects.filter(resource_id__in=resource_ids, created_at__gte=since)
        .order_by("resource_id", "-created_at")
        .values_list("resource_id", "availability_signal", "created_at")
    )
    result = {}
    for resource_id, signal, created_at in rows:
        if resource_id not in result:
            result[resource_id] = (signal, created_at)
    return result

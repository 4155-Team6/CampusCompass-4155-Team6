"""HTTP exposure of the tips feed (Phase 11 task 9, Group A).

``GET /api/tips/feed/`` returns ``tips.tips_feed`` as JSON. Tips are already
publicly readable on resource pages, so anonymous requests are allowed.
"""

from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.views.decorators.http import require_safe

from .tips import TIPS_FEED_DEFAULT_LIMIT, tips_feed


def _error(message):
    return JsonResponse({"error": message}, status=400)


def _int_param(request, name, *, label):
    """``request.GET[name]`` as an int, None when absent. Raises ValueError
    with a plain-language message when it is not a whole number."""
    raw = request.GET.get(name)
    if raw is None or raw == "":
        return None
    try:
        return int(raw)
    except ValueError:
        raise ValueError(f"{label} must be a whole number.") from None


@require_safe
def tips_feed_view(request):
    """Tips, newest first. Query parameters: ``type`` (repeatable),
    ``building``, ``resource``, ``before`` (the previous page's
    ``next_before``) and ``limit`` (clamped to the feed's maximum). Bad input
    is a 400 with a plain-language ``error``, never a 500."""
    try:
        building_id = _int_param(request, "building", label="building")
        resource_id = _int_param(request, "resource", label="resource")
        before = _int_param(request, "before", label="before")
        limit = _int_param(request, "limit", label="limit")
        feed = tips_feed(
            viewer=request.user if request.user.is_authenticated else None,
            tip_types=request.GET.getlist("type"),
            building_id=building_id,
            resource_id=resource_id,
            before=before,
            limit=TIPS_FEED_DEFAULT_LIMIT if limit is None else limit,
        )
    except ValueError as error:
        return _error(str(error))
    except ValidationError as error:
        return _error(" ".join(error.messages))
    return JsonResponse(feed)

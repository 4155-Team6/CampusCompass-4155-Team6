"""The live notification summary (Phase 20h): ``/api/notifications/summary/``.

A small JSON read the bell polls every 30 seconds while a tab is visible: the unread count
(Updates only, tips excluded, exactly the bell's own rule) and the newest five Updates. It carries a
strong ETag over its content, so a poll where nothing changed is a 304 with no body. Read-only: it
never writes ``NotificationState`` (only opening the bell page does that). No SSE or websockets: the
site runs a single synchronous gunicorn worker.
"""

import hashlib
import json

from django.http import HttpResponse, JsonResponse
from django.views.decorators.http import require_safe

from .notifications import safe_notification_link, unread_updates_count, updates_for

SUMMARY_ITEMS = 5


def summary_payload(user) -> dict:
    """``{"unread": n, "items": [{"id", "text", "link", "time"}]}``: the unread count and the
    newest ``SUMMARY_ITEMS`` Updates. ``link`` is a same-site path or "" (never off-site)."""
    items = [
        {
            "id": note.id,
            "text": note.message,
            "link": safe_notification_link(note.link_url),
            "time": note.created_at.isoformat(),
        }
        for note in updates_for(user)[:SUMMARY_ITEMS]
    ]
    return {"unread": unread_updates_count(user), "items": items}


def _etag_for(payload: dict) -> str:
    body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return '"' + hashlib.sha1(body, usedforsecurity=False).hexdigest() + '"'


def _matches(header: str, etag: str) -> bool:
    """True when an ``If-None-Match`` header (a list, possibly weak ``W/`` tags, or ``*``) names
    ``etag``."""
    candidates = [part.strip() for part in header.split(",")]
    return "*" in candidates or any(c.removeprefix("W/") == etag for c in candidates)


@require_safe
def notifications_summary(request):
    """The signed-in user's bell summary, or 401 JSON when signed out (a script, not a page, so no
    redirect to log in). 304 when ``If-None-Match`` still matches."""
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Sign in to see your notifications."}, status=401)
    payload = summary_payload(request.user)
    etag = _etag_for(payload)
    if _matches(request.headers.get("If-None-Match", ""), etag):
        response = HttpResponse(status=304)
    else:
        response = JsonResponse(payload)
    response["ETag"] = etag
    # Per user, revalidated every time: the ETag is what keeps an unchanged poll cheap.
    response["Cache-Control"] = "private, no-cache"
    response["Vary"] = "Cookie"
    return response

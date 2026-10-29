"""Refusing a request the database cannot take.

A NUL character (``%00``) in a search box or in a URL reaches PostgreSQL as part of a query and
fails there with "A string literal cannot contain NUL characters", which was a 500 on every search
box and on the calendar-feed address. Nobody types one, so the request is refused up front with a
400 and a plain sentence, before any view runs.
"""

from django.conf import settings
from django.contrib.auth import logout
from django.http import HttpResponseBadRequest
from django.shortcuts import render

from . import bans

REFUSED = "That request contains a character we can't accept. Remove it and try again."


class RefuseNulMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        query = request.META.get("QUERY_STRING", "")
        if "\x00" in request.path or "\x00" in query or "%00" in query:
            return HttpResponseBadRequest(REFUSED, content_type="text/plain; charset=utf-8")
        return self.get_response(request)


class SignOutSuspendedMiddleware:
    """A suspended student is signed out on their next request and shown the suspended page.

    Signing in is already refused and starting a ban ends open sessions, but a session that survives
    (a ban made some other way, or a request already in flight) could still register for events,
    use officer pages and so on. Checking here covers every view at once. The check is a lookup in a
    short-lived cache (``bans.is_suspended``), so it adds no database query to a request.
    Must run after ``AuthenticationMiddleware``.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated and bans.is_suspended(user):
            ban = bans.active_ban(user)
            if ban is not None:
                logout(request)
                return render(
                    request,
                    "registration/account_banned.html",
                    {"ban": ban, "support_email": settings.SUPPORT_EMAIL},
                    status=403,
                )
        return self.get_response(request)

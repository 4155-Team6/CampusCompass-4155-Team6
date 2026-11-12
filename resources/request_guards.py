"""Refusing a request the database cannot take.

A NUL character (``%00``) in a search box or in a URL reaches PostgreSQL as part of a query and
fails there with "A string literal cannot contain NUL characters", which was a 500 on every search
box and on the calendar-feed address. Nobody types one, so the request is refused up front with a
400 and a plain sentence, before any view runs.

The same goes for a form body (urlencoded or multipart): Django's own form fields refuse a NUL, but
a view that reads ``request.POST`` by hand (a room title, a username, an email address, a report
note, an id) would pass it straight to the database, so the body is checked here for every view at
once. File contents are not looked at, only the text fields and their names.
"""

from django.conf import settings
from django.contrib.auth import logout
from django.http import HttpResponseBadRequest
from django.shortcuts import render

from . import bans

BODY_METHODS = ("POST", "PUT", "PATCH")
REFUSED = "That request contains a character we can't accept. Remove it and try again."


class RefuseNulMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        query = request.META.get("QUERY_STRING", "")
        if "\x00" in request.path or "\x00" in query or "%00" in query:
            return self._refuse()
        if request.method in BODY_METHODS and self._body_has_nul(request):
            return self._refuse()
        return self.get_response(request)

    @staticmethod
    def _refuse():
        return HttpResponseBadRequest(REFUSED, content_type="text/plain; charset=utf-8")

    @staticmethod
    def _body_has_nul(request) -> bool:
        """Whether any text field name or value of a form body holds a NUL. Reading ``request.POST``
        here parses the body once; Django keeps the result, so the view reads the same data. A body
        that cannot be parsed (too large, too many fields, malformed multipart) raises the usual
        400 from Django, as it would from the view."""
        return any(
            "\x00" in key or any("\x00" in value for value in request.POST.getlist(key))
            for key in request.POST
        )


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

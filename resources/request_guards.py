"""Refusing a request the database cannot take.

A NUL character (``%00``) in a search box or in a URL reaches PostgreSQL as part of a query and
fails there with "A string literal cannot contain NUL characters", which was a 500 on every search
box and on the calendar-feed address. Nobody types one, so the request is refused up front with a
400 and a plain sentence, before any view runs.
"""

from django.http import HttpResponseBadRequest

REFUSED = "That request contains a character we can't accept. Remove it and try again."


class RefuseNulMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        query = request.META.get("QUERY_STRING", "")
        if "\x00" in request.path or "\x00" in query or "%00" in query:
            return HttpResponseBadRequest(REFUSED, content_type="text/plain; charset=utf-8")
        return self.get_response(request)

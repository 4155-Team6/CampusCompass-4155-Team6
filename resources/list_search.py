"""The ``?q=`` search shared by the list pages (My events, My clubs, Friends, Saved, Notifications).

A search is plain words: a row matches when every word appears somewhere in the text the page lets
you search (upper or lower case, any order). It runs on the server, so it works with JavaScript off,
and each page keeps its other filters in the links around it.
"""

from django.db.models import Q

MAX_QUERY_CHARS = 100


def clean_query(raw) -> str:
    """The search text with its spaces tidied and cut to ``MAX_QUERY_CHARS``; "" when there is none."""
    return " ".join((raw or "").split())[:MAX_QUERY_CHARS]


def matches(query, *texts) -> bool:
    """Whether every word of ``query`` is in the joined ``texts`` (None counts as empty)."""
    haystack = " ".join(text or "" for text in texts).lower()
    return all(word in haystack for word in query.lower().split())


def words_filter(query, *fields) -> Q:
    """A ``Q`` that keeps rows where every word of ``query`` is in at least one of ``fields``
    (each a lookup such as ``"club__name"``). An empty query keeps everything."""
    combined = Q()
    for word in query.split():
        any_field = Q()
        for field in fields:
            any_field |= Q(**{f"{field}__icontains": word})
        combined &= any_field
    return combined

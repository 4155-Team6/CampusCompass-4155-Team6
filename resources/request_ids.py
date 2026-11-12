"""Turning text from a request into an id, safely (final edge-case audit, F2 and F3).

``int()`` accepts things a database id can never be (``"٣"`` is 3, ``" 7 "`` is 7), ``str.isdigit()``
accepts things ``int()`` then rejects (``"²"``), and a number of 20 digits overflows PostgreSQL's
integer column and is a 500 when it reaches a query. Every place that reads an id from a form or a
query string uses ``positive_int`` instead: it returns a usable id or None, and None simply matches
nothing (a 404 for one object, "ignore the filter" for a list).
"""

# Ids are 32-bit integers in the database; nine digits stays inside that and is far more rows than
# this site will ever have.
MAX_ID_DIGITS = 9


def positive_int(raw) -> int | None:
    """``raw`` as a positive whole number of at most ``MAX_ID_DIGITS`` plain digits, else None.

    Only ASCII digits count: no signs, spaces, decimals, exponents or other scripts' digits. Zero is
    not an id.
    """
    if not isinstance(raw, str) or not raw.isascii() or not raw.isdigit():
        return None
    if len(raw) > MAX_ID_DIGITS:
        return None
    return int(raw) or None

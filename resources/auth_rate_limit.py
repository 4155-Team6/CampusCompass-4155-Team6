"""Per-IP limits on log in and sign-up attempts (Phase 19h).

A small cache-based counter, as P19 19h allows, because a package such as
django-ratelimit would be a new dependency. It is separate from Group D's
25-per-week submission limit (``rate_limit.py``), which is unchanged
(coordination D-2).

- Log in: 10 *failed* attempts per IP per 15 minutes. A failed attempt is a
  POST that re-renders the form (status 200); a successful one (302) is not
  counted. At the limit every POST gets the 429 page, even with the right
  password, until the window ends.
- Sign up: 5 POSTs per IP per hour, counted whether or not they succeed.

The window is fixed: it starts at the first counted attempt. Counters live
in Django's default cache. No ``CACHES`` setting exists, so that is
local memory per process: each server worker counts on its own (plan R-5).

``client_ip`` never trusts what the client says about itself: see its docstring.
"""

from functools import wraps

from django.conf import settings
from django.core.cache import cache
from django.shortcuts import render

LOGIN_FAILURES_PER_WINDOW = 10
LOGIN_WINDOW_SECONDS = 15 * 60
SIGNUPS_PER_WINDOW = 5
SIGNUP_WINDOW_SECONDS = 60 * 60


def client_ip(request) -> str:
    """The address the limits count against.

    ``settings.TRUSTED_PROXY_HOPS`` says how many proxies of ours append to ``X-Forwarded-For``.
    With none, only ``REMOTE_ADDR`` is trusted. With N, the entry N places from the right is the
    one our outermost proxy wrote (Render appends the client's address); everything to its left was
    supplied by the client and is ignored, so rotating or forging the header neither dodges a limit
    nor locks out somebody else. A header shorter than N is not from our proxy: fall back to
    ``REMOTE_ADDR``.
    """
    remote = request.META.get("REMOTE_ADDR", "") or "unknown"
    hops = settings.TRUSTED_PROXY_HOPS
    if hops <= 0:
        return remote
    entries = [e.strip() for e in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")]
    entries = [e for e in entries if e]
    if len(entries) < hops:
        return remote
    return entries[-hops]


def _key(scope, request) -> str:
    return f"cc-auth-limit:{scope}:{client_ip(request)}"


def _count(key) -> int:
    return cache.get(key, 0)


def _bump(key, window_seconds) -> None:
    # add() only sets the counter (and starts the window) when it is absent.
    cache.add(key, 0, timeout=window_seconds)
    try:
        cache.incr(key)
    except ValueError:
        # Expired between add() and incr(): start a fresh window.
        cache.set(key, 1, timeout=window_seconds)


def _wait_text(minutes) -> str:
    """The 429 page's sentence: how long to wait, in plain words."""
    unit = "minute" if minutes == 1 else "minutes"
    return f"Too many attempts from this network. Please wait {minutes} {unit} before trying again."


def _too_many(request, window_seconds):
    return render(
        request,
        "registration/rate_limited.html",
        {"minutes": window_seconds // 60, "wait_text": _wait_text(window_seconds // 60)},
        status=429,
    )


def limit_login(view):
    """Wrap the log in view: refuse POSTs at the limit, count failed ones."""

    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if request.method != "POST":
            return view(request, *args, **kwargs)
        key = _key("login", request)
        if _count(key) >= LOGIN_FAILURES_PER_WINDOW:
            return _too_many(request, LOGIN_WINDOW_SECONDS)
        response = view(request, *args, **kwargs)
        if response.status_code == 200:
            _bump(key, LOGIN_WINDOW_SECONDS)
        return response

    return wrapped


def limit_signup(view):
    """Wrap the sign-up view: refuse POSTs at the limit, count every POST."""

    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if request.method != "POST":
            return view(request, *args, **kwargs)
        key = _key("signup", request)
        if _count(key) >= SIGNUPS_PER_WINDOW:
            return _too_many(request, SIGNUP_WINDOW_SECONDS)
        _bump(key, SIGNUP_WINDOW_SECONDS)
        return view(request, *args, **kwargs)

    return wrapped


RESET_REQUESTS_PER_WINDOW = 10
RESET_WINDOW_SECONDS = 60 * 60


def limit_password_reset(view):
    """Wrap the "forgot password" view: refuse POSTs at the limit (10 an hour per IP), count every
    POST. This is on top of the per-address limit, which stops one inbox being flooded."""

    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if request.method != "POST":
            return view(request, *args, **kwargs)
        key = _key("password-reset", request)
        if _count(key) >= RESET_REQUESTS_PER_WINDOW:
            return _too_many(request, RESET_WINDOW_SECONDS)
        _bump(key, RESET_WINDOW_SECONDS)
        return view(request, *args, **kwargs)

    return wrapped

"""The officer-only attendees page for one event (docs/redesign/Event-Attendees.dc.html).

Three tabs (Going, Waitlist, Removed), a server-side name search and an All / Club members / Guests
filter, 50 people to a page. Everything is a query-string link or a form, so it works with
JavaScript off. Removing and admitting go through a confirmation page first; the actions
themselves are ``events.officer_remove_attendee`` and ``events.admit_past_capacity``.
"""

from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode

from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import dateformat, timezone
from django.utils.timesince import timesince
from django.views.decorators.http import require_safe

from .club_pages import TONES, club_initials
from .events import user_can_manage_event, visible_events_for
from .models import ClubMembership, EventRegistration

PAGE_SIZE = 50
STATUS_FOR_TAB = {
    "going": EventRegistration.Status.REGISTERED,
    "waitlist": EventRegistration.Status.WAITLISTED,
    "removed": EventRegistration.Status.REMOVED_BY_OFFICER,
}
TAB_LABELS = {"going": "Going", "waitlist": "Waitlist", "removed": "Removed"}
WHO_CHOICES = ("all", "members", "guests")


@dataclass
class AttendeeView:
    """Everything the page shows for one tab, search and filter."""

    tab: str
    query: str
    who: str
    rows: list
    page: object
    tab_counts: dict
    who_counts: dict
    show_who: bool


def attendees_url(event, *, tab="", q="", who="", page=1):
    """The attendees page with only the parameters that differ from the defaults."""
    params = {}
    if tab and tab != "going":
        params["tab"] = tab
    if q:
        params["q"] = q
    if who and who != "all":
        params["who"] = who
    if page and page > 1:
        params["page"] = page
    url = reverse("event_attendees", args=[event.pk])
    return url + (f"?{urlencode(params)}" if params else "")


def return_url(event, source):
    """Where to come back to after an action: the tab, search and filter in ``source`` (a QueryDict)."""
    tab = source.get("tab", "")
    who = source.get("who", "")
    return attendees_url(
        event,
        tab=tab if tab in STATUS_FOR_TAB else "",
        q=" ".join(source.get("q", "").split()),
        who=who if who in WHO_CHOICES else "",
    )


def _when(registration, tab, position):
    local = timezone.localtime(registration.created_at)
    if tab == "waitlist":
        return f"Waiting since {dateformat.format(local, 'M j')} · {_ordinal(position)}"
    if local.date() == timezone.localdate():
        return f"Registered today, {timesince(registration.created_at)} ago"
    return f"Registered {dateformat.format(local, 'M j')}"


def _ordinal(number):
    suffix = (
        "th" if 10 <= number % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    )
    return f"{number}{suffix}"


def attendee_view(event, *, tab, query, who, page_number):
    """The rows and counts for ``tab`` (an unknown one is Going), narrowed by the search and filter."""
    tab = tab if tab in STATUS_FOR_TAB else "going"
    who = who if who in WHO_CHOICES else "all"
    query = " ".join(query.split())
    registrations = EventRegistration.objects.filter(event=event)
    counts = {
        row["status"]: row["n"] for row in registrations.values("status").annotate(n=Count("pk"))
    }
    tab_counts = {name: counts.get(status, 0) for name, status in STATUS_FOR_TAB.items()}

    roles = {}
    if event.club_id is not None:
        roles = dict(
            ClubMembership.objects.filter(club=event.club, status=ClubMembership.Status.ACTIVE)
            .select_related("role")
            .values_list("user_id", "role__title")
        )
    in_tab = registrations.filter(status=STATUS_FOR_TAB[tab])
    member_total = in_tab.filter(user_id__in=list(roles)).count() if roles else 0
    who_counts = {
        "all": tab_counts[tab],
        "members": member_total,
        "guests": tab_counts[tab] - member_total,
    }

    shown = in_tab.select_related("user")
    if who == "members":
        shown = shown.filter(user_id__in=list(roles))
    elif who == "guests":
        shown = shown.exclude(user_id__in=list(roles))
    for term in query.split():
        shown = shown.filter(
            Q(user__username__icontains=term)
            | Q(user__first_name__icontains=term)
            | Q(user__last_name__icontains=term)
        )
    shown = shown.order_by("waitlist_position" if tab == "waitlist" else "created_at", "pk")
    page = Paginator(shown, PAGE_SIZE).get_page(page_number)
    first = (page.number - 1) * PAGE_SIZE
    rows = []
    for offset, registration in enumerate(page):
        user = registration.user
        name = user.get_full_name() or user.username
        position = registration.waitlist_position or first + offset + 1
        rows.append(
            {
                "registration": registration,
                "user": user,
                "name": name,
                "initials": club_initials(name),
                "tone": TONES[user.pk % len(TONES)],
                "when": _when(registration, tab, position),
                "role": roles.get(user.pk, "Guest"),
            }
        )
    return AttendeeView(
        tab=tab,
        query=query,
        who=who,
        rows=rows,
        page=page,
        tab_counts=tab_counts,
        who_counts=who_counts,
        show_who=event.club_id is not None,
    )


def _managed_event(request, pk):
    """The event, after checking the viewer may manage its attendees (403 if not)."""
    event = get_object_or_404(
        visible_events_for(request.user).select_related("club", "building"), pk=pk
    )
    if not user_can_manage_event(request.user, event):
        raise PermissionDenied
    return event


def _capacity(event, going, waiting):
    """The capacity card: how many seats are taken and left, and how the waitlist works."""
    if event.capacity is None:
        return {"line": f"{going} going", "detail": "There is no limit on this event."}
    left = max(event.capacity - going, 0)
    detail = f"{left} seat{'s' if left != 1 else ''} left."
    if event.waitlist_cap:
        detail += f" The waitlist opens when full, up to {event.waitlist_cap} people."
    else:
        detail += " There is no waitlist."
    return {
        "line": f"{going} of {event.capacity} going",
        "detail": detail,
        "over": going > event.capacity,
        "waiting": waiting,
    }


@require_safe
def event_attendees(request, pk):
    """The attendees page: ``?tab=going|waitlist|removed``, ``?q=`` search, ``?who=members|guests``."""
    if not request.user.is_authenticated:
        return redirect_to_login(request.get_full_path())
    event = _managed_event(request, pk)
    view = attendee_view(
        event,
        tab=request.GET.get("tab", ""),
        query=request.GET.get("q", ""),
        who=request.GET.get("who", ""),
        page_number=request.GET.get("page"),
    )
    page = view.page
    return render(
        request,
        "resources/event_attendees.html",
        {
            "event": event,
            "ended": event.end_time <= timezone.now(),
            "view": view,
            "tabs": [
                {
                    "name": name,
                    "label": label,
                    "count": view.tab_counts[name],
                    "url": attendees_url(event, tab=name),
                    "current": name == view.tab,
                }
                for name, label in TAB_LABELS.items()
            ],
            "whos": [
                {
                    "name": name,
                    "label": label,
                    "count": view.who_counts[name],
                    "url": attendees_url(event, tab=view.tab, q=view.query, who=name),
                    "current": name == view.who,
                }
                for name, label in (
                    ("all", "All"),
                    ("members", "Club members"),
                    ("guests", "Guests"),
                )
            ],
            "capacity": _capacity(event, view.tab_counts["going"], view.tab_counts["waitlist"]),
            "return_query": urlencode(
                {
                    key: value
                    for key, value in (
                        ("tab", view.tab if view.tab != "going" else ""),
                        ("q", view.query),
                        ("who", view.who if view.who != "all" else ""),
                    )
                    if value
                }
            ),
            "prev_url": (
                attendees_url(event, tab=view.tab, q=view.query, who=view.who, page=page.number - 1)
                if page.has_previous()
                else ""
            ),
            "next_url": (
                attendees_url(event, tab=view.tab, q=view.query, who=view.who, page=page.number + 1)
                if page.has_next()
                else ""
            ),
            "clear_url": attendees_url(event, tab=view.tab),
        },
    )


@require_safe
def event_attendee_confirm(request, pk, user_id, action):
    """The are-you-sure page before removing someone or admitting them past capacity."""
    if action not in ("remove", "admit"):
        raise Http404
    if not request.user.is_authenticated:
        return redirect_to_login(request.get_full_path())
    event = _managed_event(request, pk)
    wanted = (
        EventRegistration.Status.WAITLISTED
        if action == "admit"
        else None  # removing works on a going or a waitlisted person
    )
    registration = (
        EventRegistration.objects.filter(event=event, user_id=user_id)
        .select_related("user")
        .first()
    )
    open_statuses = (
        (wanted,)
        if wanted
        else (EventRegistration.Status.REGISTERED, EventRegistration.Status.WAITLISTED)
    )
    back = return_url(event, request.GET)
    if registration is None or registration.status not in open_statuses:
        messages.error(
            request, "That person is no longer on this list, so there is nothing to change."
        )
        return redirect(back)
    going = EventRegistration.objects.filter(
        event=event, status=EventRegistration.Status.REGISTERED
    ).count()
    user = registration.user
    return render(
        request,
        "resources/event_attendee_confirm.html",
        {
            "event": event,
            "action": action,
            "target": user,
            "name": user.get_full_name() or user.username,
            "was_waiting": registration.status == EventRegistration.Status.WAITLISTED,
            "over_limit": event.capacity is not None and going >= event.capacity,
            "going": going,
            "back_url": back,
            "return_pairs": parse_qsl(back.partition("?")[2]),
        },
    )

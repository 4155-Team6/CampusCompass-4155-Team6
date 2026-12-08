"""Event pages (Phase 7 Tasks 9-12, Group B): the Events tab, one event's
page, the creation/editing form, and a student's own registrations.

Registration/waitlist/visibility/notification logic is Group A's
(resources/events.py); this module only renders pages and turns a
``ValidationError`` from one of those functions into an on-page message,
the same pattern ``resources/views.py``'s ``submit_report`` already uses
for Group D's functions.
"""

import calendar
from datetime import date, datetime, time, timedelta
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Count, Exists, OuterRef, Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST, require_safe

from . import event_emails, study_cards
from .attendee_pages import return_url
from .calendar_links import add_to_calendar_links
from .club_pages import TONES, club_initials
from .clubs import user_can_post_events
from .directions import directions_for, prefers_apple_maps
from .email_gate import confirmed_email_required
from .event_forms import EventForm, RoomSessionForm, StudySessionForm
from .events import (
    accept_session_invite,
    admit_past_capacity,
    cancel_event,
    complete_past_events,
    decline_session_invite,
    invite_to_session,
    officer_remove_attendee,
    overlapping_registrations,
    reactivate_event,
    register_for_event,
    seat_outcome,
    study_course_tags,
    study_sessions_for,
    study_suggestions,
    unregister_from_event,
    user_can_manage_event,
    visible_checked_in_attendees,
    visible_events_for,
    waitlisted_message,
)
from .friends import friend_ids_of
from .models import Building, Club, ClubMembership, Event, EventRegistration
from .my_events_page import my_events_context
from .request_ids import positive_int
from .rooms import attach_session, is_room_session, room_location, upcoming_bookings

User = get_user_model()


@require_safe
def events_list(request):
    """The Events tab (task 9): every event this viewer may see (task 6),
    grouped by date. Search by title or club name, an optional club
    filter, an event-type filter (chips, item 6), and a sort toggle —
    soonest-first by default, since this is a forward-looking schedule,
    not a feed; "newest" sorts by when the event was posted instead, for
    "what did I miss" use.
    """
    visible = visible_events_for(request.user).exclude(status=Event.Status.ARCHIVED)

    query = request.GET.get("q", "").strip()
    if query:
        # Title, club or place: the building, the room and the free-text detail.
        visible = visible.filter(
            Q(title__icontains=query)
            | Q(club__name__icontains=query)
            | Q(building__name__icontains=query)
            | Q(resource__name__icontains=query)
            | Q(location_detail__icontains=query)
        )

    # ?club= may repeat (Phase 20k: the rail's club filter is multi-select); a lone ?club=5 from an
    # old link still means that one club. Blank and non-numeric values are ignored.
    selected_club_ids = list(
        dict.fromkeys(
            club_id
            for club_id in (positive_int(raw) for raw in request.GET.getlist("club"))
            if club_id
        )
    )
    scope = events_scope(request, selected_club_ids)
    if scope["mode"] == "mine":
        visible = visible.filter(scope["filter"])
    elif selected_club_ids:
        visible = visible.filter(club_id__in=selected_club_ids)

    selected_type = request.GET.get("type", "")
    if selected_type not in dict(Event.EventType.choices):
        selected_type = ""
    if selected_type:
        visible = visible.filter(event_type=selected_type)

    # ?past=1 shows ended events everywhere and ?past=0 nowhere. With neither, the calendar (month,
    # week and the phone's week strip) shows them and the list does not.
    past = request.GET.get("past", "")
    past = past if past in ("0", "1") else ""
    show_past = past == "1"
    now = timezone.now()
    sort = request.GET.get("sort", "date")
    visible = visible.select_related("club", "building")
    upcoming = visible.filter(end_time__gte=now)
    on_calendar = upcoming if past == "0" else visible
    listed = (visible if show_past else upcoming).order_by(
        "-created_at" if sort == "newest" else "start_time"
    )

    grouped = []
    current_date, current_group = None, None
    for event in listed:
        event_date = timezone.localtime(event.start_time).date()
        if event_date != current_date:
            current_date = event_date
            current_group = {"date": event_date, "events": []}
            grouped.append(current_group)
        current_group["events"].append(event)

    # Phase 11 task 2: list, week or month. With no ?view=, the page carries
    # both the list and the month grid and CSS picks one by screen width
    # (events.html), so the list stays the default on narrow screens. Every
    # view applies the same search and filters; only ?past= differs (above).
    view = request.GET.get("view", "")
    if view not in EVENT_VIEWS:
        view = ""
    today = timezone.localdate()
    month_start = _parse_month(request.GET.get("month"), today)
    week_start = _sunday_of(_parse_day(request.GET.get("week"), today))
    # Everything except the view/date choice, so switching views or paging
    # keeps the search, club, type, past and sort filters.
    # (lists(), not items(): items() keeps only the last of a repeated ?club=.)
    keep = urlencode(
        [
            (key, value)
            for key, values in request.GET.lists()
            for value in values
            if key not in ("view", "month", "week")
        ]
    )

    context = {
        "grouped_events": grouped,
        "query": query,
        "selected_club_ids": selected_club_ids,
        "scope": scope,
        "club_filter": club_filter_rows(request, selected_club_ids),
        "show_past": show_past,
        "past": past,
        "past_toggles": _past_toggles(request, view, past),
        "sort": sort,
        "selected_type": selected_type,
        "event_type_choices": Event.EventType.choices,
        "view": view,
        "keep_params": keep,
        "month_param": month_start.strftime("%Y-%m"),
        "week_param": week_start.isoformat(),
        # Phase 19d: the page header, the Today buttons and dimmed past events.
        "event_total": sum(len(group["events"]) for group in grouped),
        "now": now,
        "today_month_param": today.replace(day=1).strftime("%Y-%m"),
        "today_week_param": _sunday_of(today).isoformat(),
    }
    if view in ("", "month"):
        context["month"] = _month_grid(on_calendar, month_start, today)
    # The phone's week strip shows above the list too, so the default view needs it.
    if view in ("", "week"):
        context["week"] = _week_days(on_calendar, week_start, today)
    scope["scope_events"] = (
        context["month"]["event_count"] if context.get("month") else context["event_total"]
    )
    return render(request, "resources/events.html", context)


def _past_toggles(request, view, past):
    """The "Show past events" links: ``{"kind", "on", "url"}``, where the URL turns it the other
    way and keeps everything else. With no ``?view=`` the page holds both the calendar and the list,
    which default differently, so there is one for each and CSS shows the one that fits."""
    kinds = {"list": ["list"], "": ["calendar", "list"]}.get(view, ["calendar"])
    kept = [
        (key, value) for key, values in request.GET.lists() for value in values if key != "past"
    ]
    toggles = []
    for kind in kinds:
        on = past == "1" or (past == "" and kind == "calendar")
        url = "?" + urlencode([*kept, ("past", "0" if on else "1")])
        toggles.append({"kind": kind, "on": on, "url": url})
    return toggles


def _scope_url(request, clubs, pick=None):
    """The Events address for "My clubs" or "All clubs" (``clubs`` = "mine" / "all"), or for one
    club (``pick`` a club id), keeping every other filter and view and dropping the old club
    choice. A visitor's "mine" is the sign-in page, which brings them back here."""
    kept = [
        (key, value)
        for key, values in request.GET.lists()
        for value in values
        if key not in ("clubs", "club", "page")
    ]
    if pick is not None:
        kept.append(("club", str(pick)))
    elif clubs:
        kept.append(("clubs", clubs))
    here = request.path + ("?" + urlencode(kept) if kept else "")
    if clubs == "mine" and not request.user.is_authenticated:
        return reverse("login") + "?" + urlencode({"next": here})
    return here


def events_scope(request, selected_club_ids):
    """Which events the Events page shows: "My clubs" or "All clubs" (Events-For-You board).

    A signed-in student opens on My clubs (events from their clubs, plus events they registered
    for and study sessions they joined or host). They open on All clubs, with a hint, when they
    have no club and nothing registered, and a visitor always sees All clubs. ``?clubs=all`` and
    ``?clubs=mine`` choose one on purpose, and picking clubs (``?club=3&club=7``) is All clubs
    narrowed to those, so a link can be shared as it is.

    Returns ``{"mode", "filter", "mine_count", "all_count", "hint", "default"}``: ``filter`` is
    the Q to apply in My clubs mode (otherwise None), ``mine_count`` how many clubs the student is
    in, ``all_count`` how many approved clubs exist, ``hint`` whether to say why All clubs opened,
    and ``default`` whether nothing was asked for in the address.
    """
    user = request.user
    asked = request.GET.get("clubs", "")
    asked = asked if asked in ("all", "mine") else ""
    all_count = Club.objects.visible().count()
    result = {
        "mode": "all",
        "asked": asked,
        "mine_url": _scope_url(request, "mine"),
        "all_url": _scope_url(request, "all"),
        "filter": None,
        "mine_count": 0,
        "all_count": all_count,
        "hint": False,
        "default": not asked and not selected_club_ids,
        "signed_in": user.is_authenticated,
    }
    if not user.is_authenticated:
        return result
    my_club_ids = list(
        ClubMembership.objects.filter(user=user, status=ClubMembership.Status.ACTIVE)
        .filter(club__status=Club.Status.APPROVED)
        .values_list("club_id", flat=True)
    )
    result["mine_count"] = len(my_club_ids)
    registered = EventRegistration.objects.filter(
        event=OuterRef("pk"),
        user=user,
        status__in=[
            EventRegistration.Status.REGISTERED,
            EventRegistration.Status.WAITLISTED,
            EventRegistration.Status.COMPLETED,  # what "registered" becomes once an event ends
        ],
    )
    result["filter"] = (
        Q(club_id__in=my_club_ids)
        | Exists(registered)
        | Q(club__isnull=True, created_by=user)  # a study session you host
    )
    if selected_club_ids or asked == "all":
        return result
    if asked == "mine":
        result["mode"] = "mine"
        return result
    has_anything = (
        bool(my_club_ids)
        or EventRegistration.objects.filter(
            user=user,
            status__in=[EventRegistration.Status.REGISTERED, EventRegistration.Status.WAITLISTED],
        ).exists()
        or Event.objects.filter(club__isnull=True, created_by=user).exists()
    )
    if has_anything:
        result["mode"] = "mine"
    else:
        result["hint"] = True
    return result


EVENT_VIEWS = ("list", "week", "month")


def club_filter_rows(request, selected_ids):
    """The Events rail's club filter (Phase 20k): ``{"mine", "others", "chips", "clear_url",
    "total"}``. ``mine`` are the viewer's own clubs (an active membership, even with no events)
    and ``others`` every other club with an event they may see; each row is ``{"club", "count",
    "selected"}`` with ``count`` the viewer-visible events starting this calendar month. ``chips``
    are the selected clubs with the URL that removes each (every other filter kept), by name.
    Four queries."""
    user = request.user
    visible = visible_events_for(user).exclude(status=Event.Status.ARCHIVED)
    today = timezone.localdate()
    month_start = timezone.make_aware(datetime.combine(today.replace(day=1), time.min))
    next_month = (today.replace(day=1) + timedelta(days=32)).replace(day=1)
    month_end = timezone.make_aware(datetime.combine(next_month, time.min))
    counts = dict(
        visible.filter(club__isnull=False, start_time__gte=month_start, start_time__lt=month_end)
        .values_list("club_id")
        .annotate(total=Count("pk"))
    )
    mine_ids = set()
    if user.is_authenticated:
        mine_ids = set(
            ClubMembership.objects.filter(user=user, status=ClubMembership.Status.ACTIVE)
            .filter(club__status=Club.Status.APPROVED)
            .values_list("club_id", flat=True)
        )
    listed_ids = mine_ids | set(
        visible_events_for(user).filter(club__isnull=False).values_list("club_id", flat=True)
    )
    clubs = list(Club.objects.filter(pk__in=listed_ids).order_by("name"))
    rows = [
        {
            "club": club,
            "count": counts.get(club.pk, 0),
            "selected": club.pk in selected_ids,
            "initials": club_initials(club.name),
            "tone": TONES[club.pk % len(TONES)],
            "pick_url": _scope_url(request, None, pick=club.pk),
        }
        for club in clubs
    ]
    pairs = [(k, v) for k, values in request.GET.lists() for v in values]

    def url_without(club_id=None):
        kept = [
            (k, v) for k, v in pairs if k != "club" or (club_id is not None and v != str(club_id))
        ]
        return "?" + urlencode(kept) if kept else request.path

    picked_names = [row["club"].name for row in rows if row["selected"]]
    return {
        "picked_text": (
            picked_names[0]
            if len(picked_names) == 1
            else ", ".join(picked_names[:-1]) + " and " + picked_names[-1] if picked_names else ""
        ),
        "mine": [row for row in rows if row["club"].pk in mine_ids],
        "others": [row for row in rows if row["club"].pk not in mine_ids],
        "chips": [
            {"club": row["club"], "remove_url": url_without(row["club"].pk)}
            for row in rows
            if row["selected"]
        ],
        "clear_url": url_without(),
        "total": len(rows),
    }


# Paging far outside any real calendar (?month=9999-12, ?week=0001-01-01) overflowed
# the date arithmetic below and returned a 500, so a year outside this range is
# treated like any other bad value.
MIN_PAGE_YEAR = 1900
MAX_PAGE_YEAR = 2200


def _parse_month(value, today):
    """``?month=YYYY-MM`` as that month's first day; this month if missing, bad
    or outside MIN_PAGE_YEAR..MAX_PAGE_YEAR."""
    try:
        year, month = (int(part) for part in value.split("-"))
        parsed = date(year, month, 1)
    except (AttributeError, ValueError):
        return today.replace(day=1)
    if not MIN_PAGE_YEAR <= parsed.year <= MAX_PAGE_YEAR:
        return today.replace(day=1)
    return parsed


def _parse_day(value, today):
    """``?week=YYYY-MM-DD``; today if missing, bad or outside
    MIN_PAGE_YEAR..MAX_PAGE_YEAR."""
    try:
        parsed = date.fromisoformat(value)
    except (TypeError, ValueError):
        return today
    if not MIN_PAGE_YEAR <= parsed.year <= MAX_PAGE_YEAR:
        return today
    return parsed


def _sunday_of(day):
    return day - timedelta(days=(day.weekday() + 1) % 7)


def _events_by_day(events, first, last):
    """``{date: [event, ...]}`` for events starting on ``first``..``last``
    (local dates, inclusive), soonest first within each day."""
    start = timezone.make_aware(datetime.combine(first, time.min))
    end = timezone.make_aware(datetime.combine(last + timedelta(days=1), time.min))
    by_day = {}
    for event in events.filter(start_time__gte=start, start_time__lt=end).order_by("start_time"):
        by_day.setdefault(timezone.localtime(event.start_time).date(), []).append(event)
    return by_day


def _month_grid(events, month_start, today):
    """Sunday-first weeks covering ``month_start``'s month, each day with
    its events, plus the previous/next month for paging."""
    weeks = calendar.Calendar(firstweekday=calendar.SUNDAY).monthdatescalendar(
        month_start.year, month_start.month
    )
    by_day = _events_by_day(events, weeks[0][0], weeks[-1][-1])
    previous = (month_start - timedelta(days=1)).replace(day=1)
    following = (month_start + timedelta(days=32)).replace(day=1)
    return {
        "start": month_start,
        "weeks": [
            [
                {
                    "date": day,
                    "in_month": day.month == month_start.month,
                    "is_today": day == today,
                    "is_past": day < today,
                    "events": by_day.get(day, []),
                }
                for day in week
            ]
            for week in weeks
        ],
        "event_count": sum(len(events_that_day) for events_that_day in by_day.values()),
        "previous": previous.strftime("%Y-%m"),
        "next": following.strftime("%Y-%m"),
    }


def _week_days(events, week_start, today):
    """The seven days from ``week_start`` (a Sunday), each with its events,
    plus the previous/next week for paging."""
    days = [week_start + timedelta(days=i) for i in range(7)]
    by_day = _events_by_day(events, days[0], days[-1])
    return {
        "start": week_start,
        "end": days[-1],
        "days": [
            {"date": day, "is_today": day == today, "events": by_day.get(day, [])} for day in days
        ],
        "previous": (week_start - timedelta(days=7)).isoformat(),
        "next": (week_start + timedelta(days=7)).isoformat(),
    }


@require_safe
def event_detail(request, pk):
    event = get_object_or_404(
        visible_events_for(request.user).select_related("club", "building", "created_by"), pk=pk
    )
    if event.club_id is None and not request.user.is_authenticated:
        return redirect_to_login(request.get_full_path())
    can_manage = user_can_manage_event(request.user, event)
    registration = None
    overlaps = []
    if request.user.is_authenticated:
        registration = EventRegistration.objects.filter(user=request.user, event=event).first()
        overlaps = list(overlapping_registrations(request.user, event))

    attendees = waitlist = None
    if can_manage:
        rows = (
            EventRegistration.objects.filter(
                event=event,
                status__in=[
                    EventRegistration.Status.REGISTERED,
                    EventRegistration.Status.WAITLISTED,
                ],
            )
            .select_related("user")
            .order_by("waitlist_position", "created_at")
        )
        attendees = [r for r in rows if r.status == EventRegistration.Status.REGISTERED]
        waitlist = [r for r in rows if r.status == EventRegistration.Status.WAITLISTED]

    registered_count = EventRegistration.objects.filter(
        event=event, status=EventRegistration.Status.REGISTERED
    ).count()
    checked_in = list(visible_checked_in_attendees(request.user, event))
    waitlist_count = EventRegistration.objects.filter(
        event=event, status=EventRegistration.Status.WAITLISTED
    ).count()
    capacity = event.capacity
    inviteable = []
    if can_manage and event.club_id is None and request.user.is_authenticated:
        taken_ids = set(
            EventRegistration.objects.filter(
                event=event,
                status__in=[
                    EventRegistration.Status.REGISTERED,
                    EventRegistration.Status.WAITLISTED,
                    EventRegistration.Status.INVITED,
                ],
            ).values_list("user_id", flat=True)
        )
        inviteable = list(
            User.objects.filter(pk__in=friend_ids_of(request.user))
            .exclude(pk__in=taken_ids)
            .order_by("username")
        )

    return render(
        request,
        "resources/event_detail.html",
        {
            "event": event,
            "registration": registration,
            "overlaps": overlaps,
            "can_manage": can_manage,
            "attendees": attendees,
            "waitlist": waitlist,
            "registered_count": registered_count,
            "checked_in": checked_in,
            "waitlist_count": waitlist_count,
            # The registration card's meter; None for an event with no cap.
            "spots_left": max(0, capacity - registered_count) if capacity else None,
            # What pressing Register would do: "registered", "waitlisted" or "full" (decides the
            # button: Register / Join waitlist / a disabled Full).
            "ended": event.end_time <= timezone.now(),
            "seat": seat_outcome(capacity, event.waitlist_cap, registered_count, waitlist_count),
            "fill_percent": (
                min(100, round(100 * registered_count / capacity)) if capacity else None
            ),
            "directions": directions_for(event.building) if event.building_id else None,
            "apple_first": prefers_apple_maps(request.META.get("HTTP_USER_AGENT")),
            "inviteable": inviteable,
            "share_url": request.build_absolute_uri(request.path),
            "calendar": add_to_calendar_links(event, request=request),
        },
    )


def _error_message(error: ValidationError) -> str:
    return " ".join(error.messages)


def _event_or_404(request, pk):
    """The event ``pk`` for a view that acts on it (register, leave, invite, manage...).

    A friends-only study session the viewer cannot see is a 404, exactly like a pk that does not
    exist, so a stranger cannot learn that it exists from what a button says (a redirect and a
    message for one, a 404 for the other). Club events keep their own messages, for example "this
    event is only open to club members".
    """
    event = get_object_or_404(Event, pk=pk)
    if event.club_id is None and not visible_events_for(request.user).filter(pk=pk).exists():
        raise Http404("No such event.")
    return event


@login_required
@require_POST
@confirmed_email_required
def event_register(request, pk):
    event = _event_or_404(request, pk)
    conflicts = list(overlapping_registrations(request.user, event))
    try:
        registration = register_for_event(user=request.user, event=event)
    except ValidationError as error:
        messages.error(request, _error_message(error))
        return redirect("event_detail", pk=event.pk)

    if conflicts:
        names = ", ".join(c.event.title for c in conflicts)
        messages.warning(
            request, f"Heads up — this overlaps with {names}, which you're also registered for."
        )
    if registration.status == EventRegistration.Status.WAITLISTED:
        messages.success(request, waitlisted_message(registration.waitlist_position))
    else:
        messages.success(request, "You're registered.")
    return redirect("event_detail", pk=event.pk)


@login_required
@require_POST
def event_unregister(request, pk):
    event = _event_or_404(request, pk)
    try:
        unregister_from_event(user=request.user, event=event)
    except ValidationError as error:
        messages.error(request, _error_message(error))
    else:
        messages.success(request, "You're unregistered.")
    # "My study rooms" posts a same-site ``next`` so the list updates where the student is.
    target = request.POST.get("next", "")
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
        return redirect(target)
    return redirect("event_detail", pk=event.pk)


@login_required
def event_create(request, club_id):
    club = get_object_or_404(Club.objects.visible(), pk=club_id)
    if not user_can_post_events(request.user, club):
        raise PermissionDenied
    # The instance already belongs to the club, so Event.clean() sees a club event while the form
    # validates (a members-only event is only valid with a club). Assigning the club after
    # is_valid() made the club's own president get "Only a club event can be members-only."
    if request.method == "POST":
        form = EventForm(request.POST, instance=Event(club=club))
        if form.is_valid():
            event = form.save(commit=False)
            event.created_by = request.user
            event.save()
            messages.success(request, "Event created.")
            return redirect("event_detail", pk=event.pk)
    else:
        form = EventForm(instance=Event(club=club))
    return render(request, "resources/event_form.html", {"form": form, "club": club, "event": None})


def _postable_memberships(user):
    """The signed-in user's active memberships on approved clubs whose role can post events (the
    same rule as ``clubs.user_can_post_events``, for every club at once), with the club and role
    loaded and ``member_count`` (the club's active members), ordered by club name. One query."""
    return list(
        ClubMembership.objects.filter(
            user=user,
            status=ClubMembership.Status.ACTIVE,
            role__can_post_events=True,
            club__status=Club.Status.APPROVED,
        )
        .select_related("club", "role")
        .annotate(
            member_count=Count(
                "club__memberships",
                filter=Q(club__memberships__status=ClubMembership.Status.ACTIVE),
                distinct=True,
            )
        )
        .order_by("club__name")
    )


def _club_rows(memberships):
    """The picker's rows: the membership with the club's initials and tone for its avatar and a
    subtitle from real data ("Academic · 17 members"). Same people, same order."""
    return [
        {
            "membership": membership,
            "initials": club_initials(membership.club.name),
            "tone": TONES[membership.club_id % len(TONES)],
            "subtitle": (
                f"{membership.club.get_category_display()} · {membership.member_count} "
                f"member{'' if membership.member_count == 1 else 's'}"
            ),
        }
        for membership in memberships
    ]


@login_required
def event_create_pick(request):
    """One create-event page for every club (Phase 20k): ``/events/new/``.

    The club is chosen on the page, from only the clubs where the viewer's role can post events;
    ``?club=<id>`` preselects one (the club page links here) and a lone club is preselected. A
    viewer who can post for no club gets an explanation instead of a form. On POST the chosen club
    is checked again, here on the server: the form's radio list is only a convenience.
    """
    memberships = _postable_memberships(request.user)
    context = {
        "event": None,
        "club": None,
        "picking": True,
        "memberships": memberships,
        "rows": _club_rows(memberships),
    }
    if not memberships:
        if request.method == "POST":
            raise PermissionDenied  # nothing to post to, so a POST can only be hand-made
        return render(request, "resources/event_form.html", context)
    by_club = {membership.club_id: membership for membership in memberships}

    club = None
    club_error = ""
    if request.method == "POST":
        raw = request.POST.get("club", "")
        if positive_int(raw) in by_club:
            club = by_club[positive_int(raw)].club
        elif raw:
            # A club the viewer cannot post for (someone else's, unapproved, or made up): refuse,
            # exactly as the per-club URL does, rather than quietly picking another one.
            raise PermissionDenied
        else:
            club_error = "Choose which club this event is for."
    else:
        raw = request.GET.get("club", "")
        if positive_int(raw) in by_club:
            club = by_club[positive_int(raw)].club
        elif len(memberships) == 1:
            club = memberships[0].club

    # The instance carries the club before validation so Event.clean() sees a club event (a
    # members-only event is only valid with a club).
    if request.method == "POST":
        form = EventForm(request.POST, instance=Event(club=club))
        if form.is_valid() and club is not None:
            event = form.save(commit=False)
            event.created_by = request.user
            event.save()
            messages.success(request, "Event created.")
            return redirect("event_detail", pk=event.pk)
    else:
        form = EventForm(instance=Event(club=club))
    context.update(
        {"form": form, "selected_club_id": club.pk if club else None, "club_error": club_error}
    )
    return render(request, "resources/event_form.html", context)


@login_required
def event_edit(request, pk):
    event = _event_or_404(request, pk)
    if not user_can_manage_event(request.user, event):
        raise PermissionDenied
    form_class = StudySessionForm if event.club_id is None else EventForm
    if event.club_id is None and is_room_session(event):
        form_class = RoomSessionForm
    if request.method == "POST":
        before = event_emails.snapshot(event)  # a valid form changes `event` in place
        form = form_class(request.POST, instance=event)
        if form.is_valid():
            form.save()
            event_emails.notify_event_changed(event, before)
            messages.success(request, "Event updated.")
            return redirect("event_detail", pk=event.pk)
    else:
        form = form_class(instance=event)
    if event.club_id is None:
        return render(
            request, SESSION_FORM_TEMPLATE, _session_form_context(form, event, request.user)
        )
    return render(
        request, "resources/event_form.html", {"form": form, "club": event.club, "event": event}
    )


@login_required
@require_POST
def event_cancel(request, pk):
    event = _event_or_404(request, pk)
    # Phase 18 task 9: a club event's Manage action refuses a non-manager with a
    # 403 before any write. A study session keeps the flashed-message refusal.
    if event.club_id is not None and not user_can_manage_event(request.user, event):
        raise PermissionDenied
    try:
        cancel_event(actor=request.user, event=event)
    except ValidationError as error:
        messages.error(request, _error_message(error))
    else:
        messages.success(request, "Event cancelled. Every registrant was notified.")
    return redirect("event_detail", pk=event.pk)


@login_required
@require_POST
def event_reactivate(request, pk):
    event = _event_or_404(request, pk)
    try:
        reactivate_event(actor=request.user, event=event)
    except ValidationError as error:
        messages.error(request, _error_message(error))
    else:
        messages.success(request, "Event reactivated.")
    return redirect("event_detail", pk=event.pk)


def _after_attendee_action(request, event):
    """Back to the attendees page (same tab, search and filter) when the form came from it, else
    to the event."""
    if request.POST.get("from") == "attendees":
        return redirect(return_url(event, request.POST))
    return redirect("event_detail", pk=event.pk)


@login_required
@require_POST
def event_attendee_remove(request, pk, user_id):
    event = _event_or_404(request, pk)
    target = get_object_or_404(User, pk=user_id)
    try:
        officer_remove_attendee(actor=request.user, event=event, user=target)
    except ValidationError as error:
        messages.error(request, _error_message(error))
    else:
        messages.success(request, f"{target.username} removed from the event.")
    return _after_attendee_action(request, event)


@login_required
@require_POST
def event_attendee_admit(request, pk, user_id):
    event = _event_or_404(request, pk)
    target = get_object_or_404(User, pk=user_id)
    try:
        admit_past_capacity(actor=request.user, event=event, user=target)
    except ValidationError as error:
        messages.error(request, _error_message(error))
    else:
        messages.success(request, f"{target.username} admitted.")
    return _after_attendee_action(request, event)


@login_required
@require_safe
def my_events(request):
    """Task 12: a student's own registered/waitlisted/completed events.

    Runs ``events.complete_past_events()`` first so a status that should
    have flipped already reads correctly here even without the
    ``complete_past_events`` management command having run recently — see
    that function's docstring for why no scheduler does this
    automatically in this project.
    """
    complete_past_events()
    context = my_events_context(request.user, request.GET.get("tab", ""), request.GET.get("q", ""))
    # "Clubs I can post for" (Phase 20k): the same clubs the create-event page lists.
    postable = _postable_memberships(request.user)
    context.update({"postable": postable[:2], "postable_total": len(postable)})
    return render(request, "resources/my_events.html", context)


@require_safe
def study_list(request):
    """Study page (Phase 14 Task 7): club-less sessions this viewer may
    see, with keyword/course/mode/building/open-seat/friends-host filters.
    """
    query = request.GET.get("q", "").strip()
    course_tag = request.GET.get("course_tag", "").strip()
    meeting_mode = request.GET.get("meeting_mode", "")
    if meeting_mode not in dict(Event.MeetingMode.choices):
        meeting_mode = ""
    selected_building_id = positive_int(request.GET.get("building"))
    open_only = request.GET.get("open") == "1"
    hosted_by_friends = request.GET.get("friends") == "1"
    sessions = study_sessions_for(
        request.user,
        query=query or None,
        course_tag=course_tag or None,
        meeting_mode=meeting_mode or None,
        building_id=selected_building_id,
        open_only=open_only,
        hosted_by_friends=hosted_by_friends,
    )
    when = request.GET.get("when", "")
    now = timezone.now()
    if when == "today":
        day_start = timezone.localtime(now).replace(hour=0, minute=0, second=0, microsecond=0)
        day_end = day_start + timedelta(days=1)
        sessions = [s for s in sessions if day_start <= timezone.localtime(s.start_time) < day_end]
    elif when == "week":
        sessions = [s for s in sessions if now <= s.start_time < now + timedelta(days=7)]
    else:
        when = ""
    sessions = [s for s in sessions if s.status != Event.Status.ARCHIVED]
    if request.GET.get("past") != "1":
        sessions = [s for s in sessions if s.end_time >= now]
    sessions.sort(key=lambda session: session.start_time)
    # Phase 19g: the cards (seats, host, the viewer's action) and the "Your sessions" panel, in a
    # fixed number of queries however many sessions there are (resources/study_cards.py).
    return render(
        request,
        "resources/study.html",
        {
            "cards": study_cards.build_cards(request.user, sessions, now),
            "your_sessions": study_cards.your_sessions(request.user, now),
            "now": now,
            "sessions": sessions,
            "query": query,
            "course_tag": course_tag,
            "meeting_mode": meeting_mode,
            "selected_building_id": selected_building_id,
            "open_only": open_only,
            "hosted_by_friends": hosted_by_friends,
            "when": when,
            "meeting_mode_choices": Event.MeetingMode.choices,
            "buildings": Building.objects.order_by("name"),
            "course_tags": study_course_tags(request.user, now=now),
        },
    )


@require_safe
def study_suggest(request):
    """``/study/suggest/?q=``: JSON ``{"suggestions": [{"kind", "text"}]}`` for the Study search
    box (Phase 20j), at most 8, from the sessions this viewer may see only. An empty ``q`` gets an
    empty list. Never cached, since what a viewer may see changes with their friends."""
    found = study_suggestions(request.user, request.GET.get("q", ""))
    response = JsonResponse({"suggestions": found})
    response["Cache-Control"] = "private, no-store"
    return response


# A club-less session has its own form page (Phase 20b); club events keep event_form.html.
SESSION_FORM_TEMPLATE = "resources/session_form.html"
POPULAR_SPOTS_SHOWN = 6


def _session_form_context(form, event, user):
    """Context for session_form.html: the form, the session being edited (or None), the
    buildings most used for study sessions, as quick picks that fill the Building select, and the
    course tags in use (``course_tags``, the course field's datalist; the viewer's own visibility).
    """
    popular = list(
        Building.objects.filter(events__club__isnull=True)
        .annotate(session_count=Count("events"))
        .order_by("-session_count", "name")[:POPULAR_SPOTS_SHOWN]
    )
    return {
        "form": form,
        "club": None,
        "event": event,
        "popular_spots": popular,
        "course_tags": study_course_tags(user),
    }


def _booking_for_session(request):
    """The student's own upcoming room booking named by ``?booking=`` (or the hidden ``booking``
    field on the form), when it can still host a session; otherwise None. Anyone else's booking,
    a bad id and a finished booking are all None, so a session is then created without a room."""
    booking_id = positive_int(request.POST.get("booking") or request.GET.get("booking"))
    if booking_id is None:
        return None
    return upcoming_bookings(request.user).filter(pk=booking_id).first()


@login_required
def session_create(request):
    """Any signed-in student may host a club-less study session. ``?booking=<id>`` starts it in a
    room the student booked: the place and times are filled in, and the session is put in that
    room once it is saved."""
    booking = _booking_for_session(request)
    if request.method == "POST":
        form = StudySessionForm(request.POST)
        if form.is_valid():
            event = form.save(commit=False)
            event.club = None
            event.created_by = request.user
            event.event_type = Event.EventType.STUDY_GROUP
            event.save()
            if booking is not None:
                try:
                    attach_session(request.user, booking, event)
                except ValidationError as error:
                    messages.warning(
                        request,
                        f"Session created, but not in the room: {_error_message(error)}",
                    )
                    return redirect("event_detail", pk=event.pk)
            messages.success(request, "Session created.")
            return redirect("event_detail", pk=event.pk)
    else:
        initial = {}
        if booking is not None:
            initial = {
                "building": booking.room.building_id,
                "location_detail": room_location(booking.room),
                "start_time": booking.start_time,
                "end_time": booking.end_time,
            }
        form = StudySessionForm(initial=initial)
    context = _session_form_context(form, None, request.user)
    context["booking"] = booking
    return render(request, SESSION_FORM_TEMPLATE, context)


@login_required
@require_POST
def event_invite(request, pk):
    event = _event_or_404(request, pk)
    target = get_object_or_404(User, pk=positive_int(request.POST.get("user_id")) or 0)
    try:
        invite_to_session(actor=request.user, event=event, user=target)
    except ValidationError as error:
        messages.error(request, _error_message(error))
    else:
        messages.success(request, f"Invite sent to {target.username}.")
    return redirect("event_detail", pk=event.pk)


@login_required
@require_POST
@confirmed_email_required
def event_invite_accept(request, pk):
    event = _event_or_404(request, pk)
    try:
        accept_session_invite(actor=request.user, event=event)
    except ValidationError as error:
        messages.error(request, _error_message(error))
    else:
        messages.success(request, "You're registered.")
    return redirect("event_detail", pk=event.pk)


@login_required
@require_POST
def event_invite_decline(request, pk):
    event = _event_or_404(request, pk)
    try:
        decline_session_invite(actor=request.user, event=event)
    except ValidationError as error:
        messages.error(request, _error_message(error))
    else:
        messages.success(request, "Invite declined.")
    return redirect("event_detail", pk=event.pk)

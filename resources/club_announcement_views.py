"""The Manage announcements page and the actions on a single announcement.

Built to docs/redesign/Announcements-Manage.dc.html (officers) and Club-Public-View.dc.html (the
member's report flag). Every state is a URL, so the page works with JavaScript off: ``?q=`` and
``?f=`` search and filter, ``?page=`` pages, ``?edit=<id>`` opens that post's edit form,
``?delete=<id>`` asks to confirm, ``?pin=<id>`` asks which pinned post to unpin when three are
already pinned. The buttons post to the action routes, which redirect back to the same view of the
page.

Who may do what is ``resources.announcements`` (the ``can_post_announcements`` role flag for
managing, active membership for reporting); this module checks it before reading or writing
anything and answers 403 to a signed-in student without it.
"""

from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from .announcements import (
    FILTER_ALL,
    FILTERS,
    MAX_PINNED,
    REPORT_REASONS,
    announcement_page,
    can_read_announcements,
    delete_announcement,
    edit_announcement,
    post_announcement,
    report_announcement,
    reported_by,
    set_pinned,
    user_can_post_announcements,
)
from .forms import ClubAnnouncementEditForm, ClubAnnouncementForm
from .models import Club, ClubAnnouncement
from .request_ids import positive_int

ACTIONS = ("edit", "delete", "pin", "unpin")


def _signed_in_or_login(request):
    if request.user.is_authenticated:
        return None
    messages.error(request, "You need to be signed in to do that.")
    return redirect_to_login(request.get_full_path())


def _page_number(value) -> int:
    return int(value) if str(value or "").isdigit() and int(value) > 0 else 1


def manage_url(club, *, source=None, **extra) -> str:
    """The Manage announcements page for ``club``, keeping the search, filter and page number
    found in ``source`` (a QueryDict) and adding ``extra`` (``edit=3``, ``pin=5``...)."""
    params = {}
    if source is not None:
        query = " ".join((source.get("q") or "").split())
        if query:
            params["q"] = query
        if source.get("f") in FILTERS and source.get("f") != FILTER_ALL:
            params["f"] = source.get("f")
        if _page_number(source.get("page")) > 1:
            params["page"] = _page_number(source.get("page"))
    params.update(extra)
    url = reverse("club_announcements_manage", args=[club.pk])
    return url + ("?" + urlencode(params) if params else "")


def _managed_club(request, club_id):
    """The approved club, after checking the viewer may manage its announcements (403 if not)."""
    club = get_object_or_404(Club.objects.visible(), pk=club_id)
    if not user_can_post_announcements(request.user, club):
        raise PermissionDenied
    return club


def _manage_context(club, source, *, new_form=None, edit_form=None, editing=None):
    """The page's data for the search, filter and page in ``source`` (the query string, or the
    hidden fields of a form that failed). ``editing`` opens that post's edit form, which
    ``edit_form`` may already hold with the typed text and its errors."""
    page = announcement_page(
        club,
        query=source.get("q", ""),
        filter=source.get("f", FILTER_ALL),
        page=_page_number(source.get("page")),
    )
    everything = page.pinned + page.rows
    by_id = {item.pk: item for item in everything}

    def target(name):
        value = source.get(name, "")
        return by_id.get(int(value)) if value.isdigit() else None

    base_params = {
        key: value
        for key, value in (("q", page.query), ("f", page.filter if page.filter != "all" else ""))
        if value
    }
    pin_target = target("pin")
    pinned_choices = []
    if pin_target and not pin_target.pinned:
        pinned_choices = [
            item
            for item in ClubAnnouncement.objects.filter(club=club, pinned=True)
            if item.pk != pin_target.pk
        ]
        if len(pinned_choices) < MAX_PINNED:
            pin_target = None  # a free slot: the Pin button posts straight away
    elif pin_target:
        pin_target = None
    edit_target = editing or target("edit")
    context = {
        "club": club,
        "page": page,
        "form": new_form or ClubAnnouncementForm(),
        "edit_target": edit_target,
        "edit_form": edit_form
        or (ClubAnnouncementEditForm(instance=edit_target, prefix="e") if edit_target else None),
        "delete_target": target("delete"),
        "pin_target": pin_target,
        "pinned_choices": pinned_choices,
        "max_pinned": MAX_PINNED,
        "pinned_total": page.counts["pinned"],
        "filters": [
            ("all", "All", page.counts["all"]),
            ("pinned", "Pinned", page.counts["pinned"]),
            ("reported", "Reported", page.counts["reported"]),
        ],
        "base_params": base_params,
        "base_query": urlencode(base_params),
        "return_page": page.page.number,
    }
    return context


@require_http_methods(["GET", "HEAD", "POST"])
def club_announcements_manage(request, club_id):
    """Search, filter and read the club's announcements, and post a new one.

    A POST is the New announcement form; a good one redirects back (so a refresh does not post
    again), a bad one shows the page again with the typed text and what to fix.
    """
    bounced = _signed_in_or_login(request)
    if bounced:
        return bounced
    club = _managed_club(request, club_id)
    new_form = None
    if request.method == "POST":
        new_form = ClubAnnouncementForm(request.POST)
        if new_form.is_valid():
            try:
                post_announcement(
                    actor=request.user,
                    club=club,
                    title=new_form.cleaned_data["title"],
                    body=new_form.cleaned_data["body"],
                    pinned=new_form.cleaned_data["pinned"],
                )
            except ValidationError as error:
                new_form.add_error(None, error)
            else:
                messages.success(request, "Announcement posted. Members have been told.")
                return redirect(manage_url(club))
    context = _manage_context(club, request.GET, new_form=new_form)
    return render(request, "resources/club_announcements_manage.html", context)


@require_http_methods(["GET", "HEAD", "POST"])
def club_announcement_action(request, club_id, pk, action):
    """Edit, delete, pin or unpin one announcement. A GET opens that state of the page."""
    if action not in ACTIONS:
        raise Http404
    bounced = _signed_in_or_login(request)
    if bounced:
        return bounced
    club = _managed_club(request, club_id)
    announcement = get_object_or_404(ClubAnnouncement, pk=pk, club=club)
    if request.method != "POST":
        asks = {"edit": "edit", "delete": "delete", "pin": "pin"}
        return redirect(manage_url(club, **({asks[action]: pk} if action in asks else {})))

    back = request.POST
    try:
        if action == "edit":
            # The form gets its own copy: validating assigns the typed values to the instance it
            # holds, and edit_announcement must still see what is saved to tell whether it changed.
            form = ClubAnnouncementEditForm(
                request.POST, instance=ClubAnnouncement.objects.get(pk=announcement.pk), prefix="e"
            )
            if not form.is_valid():
                context = _manage_context(club, back, edit_form=form, editing=announcement)
                return render(request, "resources/club_announcements_manage.html", context)
            edit_announcement(
                actor=request.user,
                announcement=announcement,
                title=form.cleaned_data["title"],
                body=form.cleaned_data["body"],
            )
            messages.success(request, "Announcement saved.")
        elif action == "delete":
            delete_announcement(actor=request.user, announcement=announcement)
            messages.success(request, "Announcement deleted.")
        elif action == "unpin":
            set_pinned(actor=request.user, announcement=announcement, pinned=False)
            messages.success(request, "Unpinned.")
        else:
            replace = None
            if positive_int(back.get("unpin")):
                replace = get_object_or_404(
                    ClubAnnouncement, pk=positive_int(back.get("unpin")), club=club
                )
            try:
                set_pinned(
                    actor=request.user, announcement=announcement, pinned=True, replace=replace
                )
            except ValidationError as error:
                if replace is None:
                    # Three are pinned already: ask which one to unpin.
                    return redirect(manage_url(club, source=back, pin=pk))
                raise error
            messages.success(request, "Pinned to the top.")
    except ValidationError as error:
        messages.error(request, error.messages[0] if error.messages else str(error))
    return redirect(manage_url(club, source=back))


@require_http_methods(["GET", "HEAD", "POST"])
def club_announcement_report(request, club_id, pk):
    """A member reports an announcement to the admins: a short form, then back to the club page.

    Works without JavaScript. The club is not told who reported.
    """
    bounced = _signed_in_or_login(request)
    if bounced:
        return bounced
    club = get_object_or_404(Club.objects.visible(), pk=club_id)
    if not can_read_announcements(request.user, club):
        raise PermissionDenied
    announcement = get_object_or_404(ClubAnnouncement, pk=pk, club=club)
    back = reverse("club_detail", args=[club.pk]) + "#announcements"
    error = None
    if request.method == "POST":
        try:
            report_announcement(
                user=request.user,
                announcement=announcement,
                reason=request.POST.get("reason", ""),
                note=request.POST.get("note", ""),
            )
        except ValidationError as problem:
            error = problem.messages[0] if problem.messages else str(problem)
            if announcement.author_id == request.user.pk or reported_by(
                request.user, [announcement.pk]
            ):
                messages.error(request, error)
                return redirect(back)
        else:
            messages.success(request, "Thanks, report sent. An admin will review it.")
            return redirect(back)
    context = {
        "club": club,
        "announcement": announcement,
        "reasons": REPORT_REASONS,
        "chosen": request.POST.get("reason", ""),
        "note": request.POST.get("note", ""),
        "error": error,
        "back_url": back,
    }
    return render(request, "resources/club_announcement_report.html", context, status=200)

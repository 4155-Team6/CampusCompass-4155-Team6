"""What students are shown about reports on a place: the known issues list, the open-issue counts
for the map, and the existing reports a new one might repeat. Read-only.

Nothing here returns who reported: only titles, statuses, notes and counts. Every query goes
through ``Report.objects.shown_to``, which holds back reports the viewer may not see.
"""

import re

from django.db.models import Count
from django.utils import timezone

from .contacts import contact_for_target
from .models import Report

ACTIVE = (Report.Status.OPEN, Report.Status.IN_PROGRESS)
SUGGESTIONS_SHOWN = 3

_ORDER = {Report.Status.IN_PROGRESS: 0, Report.Status.OPEN: 1, Report.Status.RESOLVED: 2}
# Words that say nothing about which problem is meant. "problem" is here because titles filled in
# automatically start with it.
_STOPWORDS = frozenset(
    "a an and are at be been but by can cannot cant do does doesnt dont for from has have i in is "
    "isnt it its my no not of off on or out problem so that the there this to too up very was "
    "were with wont".split()
)


def _row(report):
    fixed = report.status == Report.Status.RESOLVED
    return {
        "id": report.pk,
        "title": report.title,
        "students": report.students,
        "status": report.status,
        "status_label": report.student_status,
        "note": report.status_note,
        "fixed_on": f"{timezone.localtime(report.fixed_at):%A}" if fixed else "",
    }


def known_issues(target_type, target_id, *, viewer=None, now=None):
    """Rows for a place's Known issues card: in progress, then reported, then recently fixed;
    within each, the most reported first, then the newest."""
    reports = Report.objects.visible_for(target_type, target_id, viewer=viewer, now=now).annotate(
        students=Count("voices")
    )
    ordered = sorted(
        reports, key=lambda r: (_ORDER[r.status], -r.students, -r.created_at.timestamp())
    )
    return [_row(report) for report in ordered]


def open_count(rows):
    """How many of ``known_issues``' rows are still unfixed."""
    return sum(1 for row in rows if row["status"] in ACTIVE)


def open_counts_by_place(viewer=None):
    """``{(target_type, target_id): open and in-progress reports}``, in one query."""
    counted = (
        Report.objects.shown_to(viewer)
        .filter(status__in=ACTIVE, target_type__in=Report.PLACE_TYPES)
        .values_list("target_type", "target_id")
        .annotate(n=Count("id"))
        .order_by()
    )
    return {(kind, pk): n for kind, pk, n in counted}


def title_words(text):
    """The words of ``text`` that identify a problem: lowercase, no punctuation or stopwords."""
    cleaned = re.sub(r"['’]", "", (text or "").lower())
    return {word for word in re.findall(r"[^\W_]+", cleaned) if word not in _STOPWORDS}


def similar_reports(target_type, target_id, issue_type, title, *, user):
    """Up to ``SUGGESTIONS_SHOWN`` open or in-progress reports at the place whose titles share a
    word with ``title``: the same issue type first, then the most shared words, then the newest.
    Reports ``user`` already has a voice on are left out.

    Words from the place's own name do not count, or every title naming the place would match.
    """
    contact = contact_for_target(target_type, target_id)
    place_words = title_words(contact.target_label) if contact else set()
    wanted = title_words(title) - place_words
    if not wanted:
        return []
    candidates = (
        Report.objects.shown_to(user)
        .filter(target_type=target_type, target_id=target_id, status__in=ACTIVE)
        .exclude(pk__in=user.report_voices.values("report_id"))
        .annotate(students=Count("voices"))
    )
    scored = [(len(wanted & title_words(r.title)), r) for r in candidates]
    scored = [(shared, r) for shared, r in scored if shared]
    scored.sort(
        key=lambda pair: (
            pair[1].issue_type != issue_type,
            -pair[0],
            -pair[1].created_at.timestamp(),
        )
    )
    return [_row(report) for _shared, report in scored[:SUGGESTIONS_SHOWN]]
